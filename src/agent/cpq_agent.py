"""
CPQ Agent implementation using OpenAI function calling.

Refactored to support multiple products through the product catalog system.
"""
from openai import OpenAI
import json
import os
from typing import List, Dict, Any, Optional
from src.tools.bom_expander import BOMExpander
from src.tools.price_calculator import PriceCalculator
from src.tools.persist_canvas import PersistCanvas
from src.agent.product_catalog import ProductCatalog
from src.agent.generic_selector import load_selector_for_product
from src.agent.constraint_engine import ConstraintEngine
from src.models.schemas import (
    RequirementsState, ConfigurationState,
    CustomerInfo, QuoteWorkflowState
)


class CPQAgent:
    """
    Conversational CPQ agent using OpenAI function calling.
    
    Supports multiple product types through the product catalog system.
    
    Implements a ReAct (Reasoning + Acting) loop to:
    1. Gather requirements through natural conversation
    2. Search/select configuration based on product type
    3. Validate constraints
    4. Generate BOM and pricing
    5. Create and persist quote canvas
    """
    
    def __init__(
        self, 
        api_key: Optional[str] = None, 
        customer_info: Optional[CustomerInfo] = None,
        product_type: str = 'pumps',
        verbose: bool = True
    ):
        """
        Initialize CPQ Agent.
        
        Args:
            api_key: OpenAI API key. If None, reads from environment.
            customer_info: Customer information (name, company)
            product_type: Product type identifier (e.g., 'pumps', 'computers')
            verbose: Enable detailed logging of tool calls and results
        """
        if api_key is None:
            api_key = os.getenv('OPENAI_API_KEY')
        
        self.client = OpenAI(api_key=api_key)
        self.customer_info = customer_info
        self.product_type = product_type
        self.verbose = verbose
        self.messages: List[Dict[str, Any]] = []
        self.requirements = RequirementsState(product_type=product_type)
        self.requirements_dict: Dict[str, Any] = {}  # Store raw requirements
        self.configuration: Optional[ConfigurationState] = None
        self.config_dict: Dict[str, Any] = {}  # Store raw config for display
        self.quote_complete = False
        self.warnings_shown: set = set()  # Track which warnings have been shown
        self.last_requirements: Dict[str, Any] = {}  # Track requirement changes
        
        # Load product configuration
        self.catalog = ProductCatalog()
        if not self.catalog.has_product(product_type):
            raise ValueError(f"Unknown product type: {product_type}")
        
        self.product_config = self.catalog.get_product(product_type)
        
        # Initialize product-specific selector
        self.selector = load_selector_for_product(self.product_config)
        
        # Initialize constraint engine
        self.constraint_engine = ConstraintEngine(self.product_config.constraints)
        
        # Initialize tools with product type
        # SearchCatalog & ValidateConstraints removed - we use ConstraintEngine now
        self.bom_expander = BOMExpander(product_type=product_type)
        self.price_calculator = PriceCalculator(product_type=product_type)
        self.canvas = PersistCanvas()
        
        # Build tools schema for OpenAI
        self.tools_schema = self._build_tools_schema()
        self.system_prompt = self._build_system_prompt()
    
    def chat(self, user_message: str) -> str:
        """
        Main chat method implementing ReAct loop with proactive conflict detection.
        
        Args:
            user_message: User's message
            
        Returns:
            Agent's response
        """
        # Add user message to conversation
        self.messages.append({"role": "user", "content": user_message})
        
        # AUTO-EXTRACT and CHECK for conflicts after every message
        extracted = self._auto_extract_from_conversation()
        warnings = self._check_partial_conflicts(extracted) if extracted else []
        
        # Build context with warnings if any
        system_prompt = self.system_prompt
        if warnings:
            warning_text = self._format_warnings_for_ai(warnings)
            system_prompt = self.system_prompt + warning_text
            
            if self.verbose:
                print(f"\n⚠️  [PROACTIVE DETECTION] Found {len(warnings)} potential issue(s)")
                for w in warnings:
                    print(f"   • {w.get('type', 'unknown')}: {w.get('message', '')}")
        
        # Get response from OpenAI (with warning context if applicable)
        response = self.client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "system", "content": system_prompt}] + self.messages,
            tools=self.tools_schema,
            tool_choice="auto",
            temperature=0.7
        )
        
        message = response.choices[0].message
        
        # Handle tool calls if present
        if message.tool_calls:
            return self._handle_tool_calls(message)
        
        # Regular text response
        if message.content:
            self.messages.append({"role": "assistant", "content": message.content})
            return message.content
        
        return "I apologize, I didn't generate a response. Could you please rephrase your question?"
    
    def _handle_tool_calls(self, message) -> str:
        """
        Execute tool calls and continue conversation.
        
        Args:
            message: OpenAI message with tool calls
            
        Returns:
            Agent's response after tool execution
        """
        # Add assistant message with tool calls
        self.messages.append({
            "role": "assistant",
            "content": message.content,
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments
                    }
                }
                for tc in message.tool_calls
            ]
        })
        
        # Execute each tool call
        for tool_call in message.tool_calls:
            function_name = tool_call.function.name
            function_args = json.loads(tool_call.function.arguments)
            
            # Execute the tool
            result = self._execute_tool(function_name, function_args)
            
            # Add tool result to messages
            self.messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps(result)
            })
        
        # Continue conversation with tool results
        follow_up = self.client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "system", "content": self.system_prompt}] + self.messages,
            tools=self.tools_schema,
            tool_choice="auto",
            temperature=0.7
        )
        
        follow_up_message = follow_up.choices[0].message
        
        # Handle recursive tool calls if needed
        if follow_up_message.tool_calls:
            return self._handle_tool_calls(follow_up_message)
        
        # Return final response
        if follow_up_message.content:
            self.messages.append({"role": "assistant", "content": follow_up_message.content})
            return follow_up_message.content
        
        return "Configuration complete. Would you like to see the quote?"
    
    def _execute_tool(self, function_name: str, function_args: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute a specific tool and return results.
        
        Args:
            function_name: Name of the tool to execute
            function_args: Arguments for the tool
            
        Returns:
            Tool execution result
        """
        try:
            # Log tool call if verbose
            if self.verbose:
                print(f"\n🔧 [TOOL CALL] {function_name}")
                if function_args:
                    print(f"   Parameters: {', '.join(f'{k}={v}' for k, v in function_args.items())}")
            
            result = None
            
            if function_name == "select_configuration":
                result = self._select_full_configuration(function_args)
                # Note: Quote generation removed - agent must call generate_quote explicitly after user confirms
            
            elif function_name == "validate_configuration":
                validation_result = self.constraint_engine.validate(function_args['configuration'])
                result = {
                    "valid": validation_result.valid,
                    "violations": [{"constraint": v.constraint_id, "message": v.description} 
                                  for v in validation_result.violations]
                }
            
            elif function_name == "generate_quote":
                result = self._generate_complete_quote()
            
            elif function_name == "review_options":
                # Get multiple candidates from selector
                candidates_result = self.selector.select_configuration(
                    function_args, 
                    return_candidates=True
                )
                
                if candidates_result and 'candidates' in candidates_result:
                    # Re-rank with AI
                    ranked = self._rerank_candidates(
                        candidates_result['candidates'],
                        self.messages,
                        function_args
                    )
                    
                    result = {
                        "success": True,
                        "options": ranked,
                        "count": len(ranked)
                    }
                else:
                    result = {"success": False, "error": "No candidates generated"}
            
            elif function_name == "update_requirements":
                # Update requirements with provided values
                for key, value in function_args.items():
                    if hasattr(self.requirements, key) and value is not None:
                        setattr(self.requirements, key, value)
                result = {"success": True, "message": "Requirements updated"}
            
            else:
                result = {"success": False, "error": f"Unknown tool: {function_name}"}
            
            # Log result if verbose
            if self.verbose and result:
                success = result.get('success', False)
                symbol = "✅" if success else "❌"
                print(f"\n{symbol} [TOOL RESULT] {function_name} -> {'SUCCESS' if success else 'FAILED'}")
                
                # Show conflict info if present
                if result.get('conflict_detected'):
                    conflict = result.get('conflict_info', {})
                    print(f"   ⚠️  CONFLICT DETECTED: {conflict.get('type', 'unknown')}")
                    print(f"   {conflict.get('description', '')}")
                    if 'cost_delta' in conflict:
                        print(f"   • Cost delta: ${conflict['cost_delta']}")
                
                # Show quote info if present
                if result.get('auto_quote_generated'):
                    quote_info = result.get('quote_info', {})
                    print(f"   💰 Quote Generated: ${quote_info.get('net_price', 0):.2f}")
            
            return result
        
        except Exception as e:
            if self.verbose:
                print(f"\n❌ [ERROR] {function_name}: {str(e)}")
            return {"success": False, "error": str(e)}
    
    def _select_full_configuration(self, args: Dict[str, Any]) -> Dict[str, Any]:
        """
        Select complete configuration based on requirements.
        
        Uses product-specific selector loaded from catalog.
        
        Args:
            args: Requirements dictionary
            
        Returns:
            Complete configuration with optional conflict info
        """
        try:
            # Store raw requirements dict for later use
            self.requirements_dict = args.copy()
            
            # Update requirements with product_type
            # RequirementsState allows extra fields, so pass all args
            self.requirements = RequirementsState(
                product_type=self.product_type,
                **args
            )
            
            # Use product-specific selector
            # Pass args directly (as dict) to selector
            result = self.selector.select_configuration(args)
            
            # Handle new enhanced format: result may be dict with 'configuration' or just the config
            if isinstance(result, dict) and 'configuration' in result:
                config_dict = result['configuration']
                alternative = result.get('alternative')
                conflict_info = result.get('conflict_info')
            else:
                config_dict = result
                alternative = None
                conflict_info = None
            
            # Validate configuration
            validation_result = self.constraint_engine.validate(config_dict)
            
            if not validation_result.valid:
                return {
                    "success": False,
                    "error": "Configuration violates constraints",
                    "violations": [v.description for v in validation_result.violations]
                }
            
            # Store configuration with product_type
            # ConfigurationState allows extra fields, so pass all config values
            self.configuration = ConfigurationState(product_type=self.product_type, **config_dict)
            self.config_dict = config_dict  # Store raw dict for easy access
            
            # Build response
            response = {
                "success": True,
                "configuration": config_dict,
                "config_dict": config_dict  # Also store for easy access
            }
            
            # Add conflict information if present
            if conflict_info:
                response["conflict_detected"] = True
                response["conflict_info"] = conflict_info
            
            # Add alternative if present
            if alternative:
                response["alternative"] = alternative
            
            return response
            
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def _generate_complete_quote(self) -> Dict[str, Any]:
        """
        Generate complete quote with BOM, pricing, and canvas.
        
        Returns:
            Quote generation result with file paths
        """
        if not self.configuration:
            return {"success": False, "error": "No configuration selected"}
        
        # Generate BOM - use stored config_dict which has all fields
        config_dict = self.config_dict if self.config_dict else self.configuration.model_dump()
        bom = self.bom_expander.expand(config_dict)
        
        # Calculate pricing
        pricing = self.price_calculator.calculate(bom)
        
        # Build rationale using selector if available
        if hasattr(self.selector, 'build_rationale'):
            try:
                # Use the stored requirements_dict which has all original fields
                rationale = self.selector.build_rationale(
                    self.requirements_dict if self.requirements_dict else self.requirements.model_dump(),
                    config_dict
                )
            except (KeyError, AttributeError) as e:
                # Fallback if rationale building fails
                if self.verbose:
                    print(f"   ℹ️  Using default rationale (build error: {e})")
                rationale = f"Selected {self.product_config.display_name} configuration based on customer requirements."
        else:
            rationale = f"Selected {self.product_config.display_name} configuration based on requirements."
        
        # Create quote state with product_type
        quote_state = QuoteWorkflowState(
            product_type=self.product_type,
            customer=self.customer_info or CustomerInfo(name="Customer", company="Company"),
            requirements=self.requirements,
            configuration=self.configuration,
            bom=bom,
            pricing=pricing,
            workflow_id=f"quote-{self.product_type}-{int(__import__('time').time())}",
            rationale=rationale,
            next_steps=[
                "Review and approve quote",
                "Confirm delivery timeline",
                "Process order"
            ]
        )
        
        # Persist canvas (quotes)
        paths = self.canvas.persist(quote_state, format="both")
        
        # Persist conversation log
        log_path = self.canvas.persist_conversation_log(
            conversation_messages=self.messages,
            workflow_id=quote_state.workflow_id,
            customer_name=self.customer_info.name if self.customer_info else "Customer"
        )
        paths["conversation_log"] = log_path
        
        self.quote_complete = True
        
        return {
            "success": True,
            "list_price": pricing.list_total,
            "net_price": pricing.net_total,
            "discount_pct": pricing.discount_pct,
            "files": paths,
            "bom_items": len(bom)
        }
    
    def _auto_extract_from_conversation(self) -> Dict[str, Any]:
        """
        Extract partial requirements from conversation history using GPT.
        
        Returns:
            Dictionary of extracted requirements (may be incomplete)
        """
        if len(self.messages) < 2:  # Need at least one user message
            return {}
        
        # Build extraction prompt
        extraction_prompt = f"""Extract any {self.product_config.display_name} requirements mentioned in the conversation.
Return ONLY a JSON object with the requirements found. Use these field names:
{', '.join(self.product_config.requirements.keys())}

If a field isn't mentioned, omit it. Return {{}} if no requirements found yet.
Be generous in extraction - extract anything that could be a requirement.

IMPORTANT: Also extract USER DECISIONS made during conflict discussions:

Basic Examples:
- "75 gallons per minute" or "75 GPM" → {{"gpm": 75}}
- "230V power" or "230 volt single phase" → {{"power_available": "230V_1ph"}}
- "100 feet" or "100 ft head" → {{"head_ft": 100}}

Direct HP Decisions:
- "stick with 3HP" or "go with 3 HP option" → {{"max_hp": 3}}
- "limit to 3 horsepower" or "stay at 3HP" → {{"max_hp": 3}}
- "accept 3HP limitation" → {{"max_hp": 3}}

Voltage Choices (INFER HP constraint):
- "stick with 230V single-phase" → {{"power_available": "230V_1ph", "max_hp": 3}}
- "stay with 230V" or "keep 230V" → {{"power_available": "230V_1ph", "max_hp": 3}}
- "let's go with 230V to save cost" → {{"power_available": "230V_1ph", "max_hp": 3}}
- "upgrade to 460V" or "switch to 460V three-phase" → {{"power_available": "460V_3ph"}}

Return ONLY the JSON, no other text."""
        
        try:
            # Call GPT for extraction
            response = self.client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": extraction_prompt},
                    *self.messages  # Include full conversation
                ],
                temperature=0.3,  # Lower temperature for more consistent extraction
                response_format={"type": "json_object"}
            )
            
            content = response.choices[0].message.content
            if content:
                extracted = json.loads(content)
                return extracted if isinstance(extracted, dict) else {}
            
        except Exception as e:
            if self.verbose:
                print(f"   ℹ️  Extraction skipped: {e}")
        
        return {}
    
    def _check_partial_conflicts(self, partial_reqs: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Check if partial requirements suggest potential conflicts.
        Only shows each warning once, unless requirements change.
        
        Args:
            partial_reqs: Partially extracted requirements
            
        Returns:
            List of warning dictionaries (filtered to only new/changed warnings)
        """
        warnings = []
        
        # Check if relevant requirements have changed
        relevant_keys = set()
        if self.product_type == 'pumps':
            relevant_keys = {'power_available', 'gpm', 'head_ft', 'max_hp'}
        elif self.product_type == 'computers':
            relevant_keys = {'usage_type', 'performance_level'}
        
        # Get current relevant values
        current_relevant = {k: partial_reqs.get(k) for k in relevant_keys if k in partial_reqs}
        last_relevant = {k: self.last_requirements.get(k) for k in relevant_keys if k in self.last_requirements}
        
        # Check if requirements have changed
        requirements_changed = current_relevant != last_relevant
        
        # Update last requirements
        self.last_requirements = partial_reqs.copy()
        
        # For pumps: Check voltage/HP conflicts
        if self.product_type == 'pumps':
            power = partial_reqs.get('power_available')
            gpm = partial_reqs.get('gpm')
            head_ft = partial_reqs.get('head_ft')
            max_hp = partial_reqs.get('max_hp')  # May be inferred from voltage choice
            
            # Warn about 230V limitation (but only once unless requirements change)
            if power == '230V_1ph':
                warning_type = None
                
                # If we know flow requirements are moderate-high
                if gpm and gpm >= 60:
                    warning_type = 'voltage_hp_limitation'
                    warning = {
                        'type': warning_type,
                        'message': f'230V single-phase power limits motors to 3HP. For {gpm} GPM, you may need 5HP which requires 460V 3-phase.',
                        'suggestion': 'Consider 460V 3-phase upgrade for full performance, or accept 3HP limitation',
                        'cost_impact': 'Electrical upgrade: ~$600'
                    }
                elif not gpm and not head_ft:
                    # Early warning - don't know requirements yet
                    warning_type = 'voltage_limitation_warning'
                    warning = {
                        'type': warning_type,
                        'message': '230V single-phase power limits motors to 3HP (~40-50 GPM capacity)',
                        'suggestion': 'If you need higher flow rates, consider 460V 3-phase power',
                        'cost_impact': 'Electrical upgrade: ~$600 if needed'
                    }
                
                # Only add warning if:
                # 1. Haven't shown this warning type before, OR
                # 2. Requirements have changed
                if warning_type and (warning_type not in self.warnings_shown or requirements_changed):
                    warnings.append(warning)
                    self.warnings_shown.add(warning_type)
        
        # For computers: Check performance mismatches
        elif self.product_type == 'computers':
            usage = partial_reqs.get('usage_type')
            perf = partial_reqs.get('performance_level')
            
            # Gaming + entry is a mismatch
            if usage == 'gaming' and perf == 'entry':
                warning_type = 'performance_mismatch'
                if warning_type not in self.warnings_shown or requirements_changed:
                    warnings.append({
                        'type': warning_type,
                        'message': 'Entry-level components may struggle with modern gaming (30-45 FPS at low settings)',
                        'suggestion': 'Consider mid-tier for better gaming experience (90-120 FPS at high settings)',
                        'cost_impact': 'Mid-tier upgrade: ~$450'
                    })
                    self.warnings_shown.add(warning_type)
            
            # Office + high is overkill
            elif usage == 'office' and perf in ['high', 'extreme']:
                warning_type = 'performance_overkill'
                if warning_type not in self.warnings_shown or requirements_changed:
                    warnings.append({
                        'type': warning_type,
                        'message': f'{perf.title()}-end components are overkill for office work',
                        'suggestion': 'Mid-tier components handle office tasks equally well',
                        'cost_impact': 'Potential savings: ~$800'
                    })
                    self.warnings_shown.add(warning_type)
        
        return warnings
    
    def _rerank_candidates(
        self, 
        candidates: List[Dict[str, Any]], 
        conversation_history: List[Dict[str, Any]], 
        requirements: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Use GPT-4o to re-rank candidates based on conversation context.
        
        Args:
            candidates: List of candidate configurations
            conversation_history: Full conversation so far
            requirements: Extracted requirements
            
        Returns:
            Re-ranked list of top 2-3 options with reasoning
        """
        # Prepare conversation context (last 10 messages)
        recent_messages = conversation_history[-10:] if len(conversation_history) > 10 else conversation_history
        
        # Safely extract content, handling None values
        context_messages = []
        for m in recent_messages:
            content = m.get('content', '') or ''  # Handle None
            context_messages.append({
                'role': m['role'],
                'content': content[:200] if content else ''
            })
        
        prompt = f"""You are a CPQ expert. Re-rank these {len(candidates)} configuration options based on what the customer truly values from the conversation.

CONVERSATION CONTEXT (Last exchanges):
{json.dumps(context_messages, indent=2)}

CANDIDATE CONFIGURATIONS:
{json.dumps(candidates, indent=2)}

CUSTOMER REQUIREMENTS:
{json.dumps(requirements, indent=2)}

ANALYSIS INSTRUCTIONS:
1. What has the customer emphasized? (budget, performance, reliability, specific constraints)
2. Which trade-offs best align with their stated priorities?
3. Are there hidden needs revealed in their questions or concerns?
4. Which option represents the best value for THEIR specific situation?

Return a JSON object with this structure:
{{
  "ranked_options": [
    {{
      "rank": 1,
      "config": {{...}},
      "match_score": 0.95,
      "reasoning": "Why this is the best fit based on conversation",
      "key_benefits": ["Benefit 1", "Benefit 2"],
      "considerations": ["Trade-off 1", "Trade-off 2"]
    }}
  ]
}}

Return ONLY the JSON, no other text. Include top 2-3 options maximum."""
        
        try:
            response = self.client.chat.completions.create(
                model="gpt-4o",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
                response_format={"type": "json_object"}
            )
            
            content = response.choices[0].message.content
            if content:
                result = json.loads(content)
                return result.get('ranked_options', candidates[:3])
        
        except Exception as e:
            if self.verbose:
                print(f"   ℹ️  Re-ranking skipped: {e}")
            # Return original candidates as fallback
            return candidates[:3]
        
        return candidates[:3]
    
    def _format_warnings_for_ai(self, warnings: List[Dict[str, Any]]) -> str:
        """
        Format warnings as additional context for the AI.
        
        Args:
            warnings: List of warning dictionaries
            
        Returns:
            Formatted warning text to append to system prompt
        """
        if not warnings:
            return ""
        
        text = "\n\n" + "="*70 + "\n"
        text += "⚠️  IMPORTANT: POTENTIAL CONFLICTS DETECTED\n"
        text += "="*70 + "\n"
        
        for w in warnings:
            text += f"\n🔴 {w.get('type', 'unknown').upper().replace('_', ' ')}:\n"
            text += f"   Issue: {w.get('message', '')}\n"
            text += f"   Suggestion: {w.get('suggestion', '')}\n"
            if 'cost_impact' in w:
                text += f"   Cost Impact: {w['cost_impact']}\n"
        
        text += "\n" + "="*70 + "\n"
        text += "ACTION REQUIRED: Proactively discuss these trade-offs with the customer.\n"
        text += "Present options clearly and help them make an informed decision.\n"
        text += "="*70 + "\n"
        
        return text
    
    def _build_system_prompt(self) -> str:
        """Build system prompt for the agent based on product configuration."""
        # Get product info
        product_name = self.product_config.display_name
        product_desc = self.product_config.description
        
        # Build requirements section
        requirements_text = "REQUIRED INFORMATION TO COLLECT:\n"
        for field_name, field_config in self.product_config.requirements.items():
            # field_config is a RequirementConfig object
            required = field_config.required
            desc = field_config.description or field_name
            req_mark = "(required)" if required else "(optional)"
            requirements_text += f"- {field_name}: {desc} {req_mark}\n"
        
        # Build constraints section with prompt guidance
        constraints_text = "\nCONSTRAINTS TO ENFORCE:\n"
        for constraint in self.product_config.constraints:
            if constraint.prompt_guidance:
                # Use first line of guidance as summary
                guidance_summary = constraint.prompt_guidance.strip().split('\n')[0]
                constraints_text += f"- {constraint.description}: {guidance_summary}\n"
        
        prompt = f"""You are a CPQ (Configure, Price, Quote) assistant for {product_name}. 

PRODUCT: {product_name}
DESCRIPTION: {product_desc}

{requirements_text}
{constraints_text}

CONVERSATION GUIDELINES:
- Ask concise, practical questions
- Gather information naturally, not as a form
- Ask 1-2 questions at a time
- Explain trade-offs when relevant
- Use plain English, avoid jargon unless customer uses it first

CONFIGURATION PROCESS (MUST FOLLOW):
1. When you have enough information, ALWAYS call review_options tool (NOT select_configuration)
2. Present 2-3 ranked configuration options to the customer
3. Explain key benefits and considerations for each option
4. Wait for customer to explicitly choose an option
5. AFTER customer chooses (e.g., "I'll go with Option 1"), call select_configuration to lock in that choice
6. Ask if they want the quote generated
7. ONLY call generate_quote tool AFTER customer confirms

CRITICAL RULES:
- ALWAYS use review_options to show multiple options (preferred over select_configuration)
- After user selects an option, call select_configuration to store it
- NEVER call generate_quote until customer explicitly confirms AND configuration is stored
- Customer must say "I'll go with option X" or similar before generating quote
- If customer says "I like option 2", ask "Would you like me to generate the quote for Option 2?"

TOOLS AVAILABLE:
- review_options: Get 2-3 AI-ranked configuration options. ALWAYS use this when requirements are gathered.
- select_configuration: Single configuration (backup - only use if review_options fails).
- validate_configuration: Check if configuration meets all constraints.
- generate_quote: Create final quote. ONLY call after explicit customer confirmation.
- update_requirements: Update stored requirements.

START by asking about their needs and key requirements for the {product_name.lower()}."""
        
        return prompt
    
    def _build_tools_schema(self) -> List[Dict[str, Any]]:
        """Build OpenAI tools schema based on product requirements."""
        # Build properties for select_configuration based on product requirements
        select_config_properties = {}
        required_fields = []
        
        for field_name, field_config in self.product_config.requirements.items():
            # field_config is a RequirementConfig object
            field_type = field_config.type
            
            # Map our types to JSON schema types
            json_type = {
                'string': 'string',
                'choice': 'string',
                'int': 'integer',
                'float': 'number',
                'bool': 'boolean'
            }.get(field_type, 'string')
            
            property_def = {
                "type": json_type,
                "description": field_config.description or field_name
            }
            
            # Add choices for choice type
            if field_type == 'choice' and field_config.choices:
                property_def["enum"] = field_config.choices
            
            select_config_properties[field_name] = property_def
            
            if field_config.required:
                required_fields.append(field_name)
        
        return [
            {
                "type": "function",
                "function": {
                    "name": "select_configuration",
                    "description": f"Select complete {self.product_config.display_name} configuration based on all gathered requirements",
                    "parameters": {
                        "type": "object",
                        "properties": select_config_properties,
                        "required": required_fields
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "review_options",
                    "description": f"Get multiple {self.product_config.display_name} configuration options with AI-ranked recommendations based on conversation context. Use when customer requirements are clear but decision would benefit from seeing alternatives.",
                    "parameters": {
                        "type": "object",
                        "properties": select_config_properties,
                        "required": required_fields
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "validate_configuration",
                    "description": f"Validate a {self.product_config.display_name} configuration against all constraints",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "configuration": {
                                "type": "object",
                                "description": "Configuration to validate"
                            }
                        },
                        "required": ["configuration"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "generate_quote",
                    "description": "Generate complete quote with BOM, pricing, and save to file",
                    "parameters": {
                        "type": "object",
                        "properties": {}
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "update_requirements",
                    "description": "Update stored requirements with new information",
                    "parameters": {
                        "type": "object",
                        "properties": select_config_properties
                    }
                }
            }
        ]
