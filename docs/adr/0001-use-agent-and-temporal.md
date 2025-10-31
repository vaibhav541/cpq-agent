# ADR 0001: Use Agent Architecture with Temporal Workflow Orchestration


## Context

We needed to build a Configure, Price, Quote (CPQ) system that could:

1. **Conversationally gather requirements** from buyers through natural dialogue
2. **Select appropriate configurations** based on complex business rules
3. **Validate constraints** across multiple interconnected options
4. **Generate accurate pricing** with BOMs and discount rules
5. **Produce professional quotes** with rationale and next steps
6. **Support multiple product types** (initially pumps, with plans to expand)
7. **Maintain state reliably** across a multi-step process

### Key Challenges

- **Conversational AI** must feel natural but trigger deterministic business logic
- **Determinism** - business rules must be consistent, not subject to LLM hallucination, also solve conflicts
- **Extensibility** (additional) - system must support multiple product types with different requirements
- **Testability** - must validate exact configurations and prices programmatically

## Approach

### Where Business Logic Lives

I built all 5 tools FIRST, before connecting the LLM:
- `search_catalog` - reads CSV files
- `validate_constraints` - checks rules
- `bom_expander` - maps components
- `price_calculator` - does math

Each tool is a pure function. Same input → same output. Zero LLM calls inside the tools.

Then I connected the agent, and all it does is decide WHEN to call which tool. It doesn't calculate anything itself.

Why this worked:
- Could test tools independently without any LLM
- All business logic is in code, not hidden in prompts
- When LLM calls `price_calculator`, it gets the ACTUAL price, not a guess
- Spec's test scenarios (±$1 accuracy) would be impossible if LLM was doing math

The alternative would've been embedding rules in prompts and having the LLM generate configurations directly. But that's asking the LLM to be a calculator - exactly what it's bad at.



### When to Validate Constraints

I had two options:

**Option 1: Validate After Every Response** ✅ (Chosen)

Check constraints immediately after each user response. If "230V power" conflicts with their "75 GPM" need, stop and explain right then with alternatives.

Why: Users don't know 230V limits HP. Better to catch conflicts early than waste 8 questions before saying "this won't work."

Downside: More LLM calls, slightly longer conversation. But early feedback >>> late surprises.

**Option 2: Let It Flow, Validate at End** ❌ (Rejected)

Let conversation be natural, use prompt to guide away from bad combos, validate hard before pricing.

Why not:
- LLMs can ignore prompts if user contradicts them
- Hoping prompts enforce rules isn't deterministic - it's probabilistic
- Late validation wastes everyone's time

The spec demanded "deterministic validation." Option 1 delivers that.



### Conflict Resolution

Users don't know what they don't know. Someone says "I have 230V power" and "I need 75 GPM" with NO IDEA these are incompatible.

So instead of validating silently and saying "invalid," I:
1. Detect the conflict immediately
2. Explain WHY it's a problem
3. Show real alternatives with trade-offs

Example:
```
⚠️ 230V limits you to 3HP, but 75 GPM needs 5HP.
  Option 1: Reduce to 40 GPM (works with your 230V)
  Option 2: Upgrade to 460V (supports the 5HP you need)
```

This turned validation from "computer says no" into helpful guidance.

### AI-Powered Option Selection

One "optimal" configuration assumes I know what matters most to the customer. But I don't - until they tell me through the conversation.

So instead of recommending one pump, the system generates 2-4 viable candidates with different trade-offs. AI analyzes what the customer emphasized (budget, performance, reliability) and ranks options by best fit.

This lets customers choose based on their actual priorities, which usually emerge during the conversation. Budget-conscious buyers pick the economical option. Performance-focused buyers see why the premium configuration costs more.

Choices create trust. One recommendation feels like "here's what you're buying." Multiple options with clear trade-offs feels like "here's what makes sense for your situation."

### Product Catalog System
The system supports adding multiple products without changing the code. We only need to provide data files for it.
- **Plugin architecture** - Each product type has its own module
- **Product configs** - YAML-based configuration per product
- **Selection logic** - Product-specific selection rules
- **Universal interface** - Common API across all products

### Data Flow


```mermaid
flowchart TD
    Start([⚙️ Temporal: Start Workflow])
    
    Start --> Loop{Requirements<br/>Complete?}
    
    Loop -->|No| Ask[🤖 Agent: Ask Question]
    Ask --> Answer[👤 User: Provides Answer]
    Answer --> Parse[📝 Parse Response]
    Parse --> Validate[✅ validate_constraints:<br/>Check conflicts]
    Validate --> ConflictCheck{Conflicts<br/>Detected?}
    
    ConflictCheck -->|Yes| Explain[🤖 Explain conflict<br/>and ask clarification]
    Explain --> Loop
    
    ConflictCheck -->|No| Loop
    
    Loop -->|Yes| Search[🔍 search_catalog:<br/>Find matching pump]
    
    Search --> Generate[🎯 Product Selector:<br/>Generate candidates]
    
    Generate --> V1[✅ validate_constraints:<br/>Check primary config]
    V1 --> V2[✅ validate_constraints:<br/>Check alternative config]
    
    V2 --> Detect[🔍 Conflict Detection:<br/>Identify trade-offs]
    Detect --> Options[📋 Generate Options<br/>with trade-off analysis]
    
    Options --> Rerank[🤖 AI Re-Rank:<br/>Analyze conversation<br/>& rank by best fit]
    Rerank --> Present[🤖 Agent: Present<br/>ranked options]
    Present --> Select[👤 User: Select option]
    
    Select --> Lock[🔒 Lock Configuration]
    Lock --> FinalV[✅ validate_constraints:<br/>Final validation]
    
    FinalV --> Valid{Valid?}
    Valid -->|No| Present
    Valid -->|Yes| Confirm[🤖 Agent: Generate quote?]
    
    Confirm --> Yes[👤 User: Yes]
    Yes --> Expand[📦 bom_expander:<br/>Generate BOM]
    
    Expand --> Price[💰 price_calculator:<br/>Calculate pricing]
    Price --> Save[💾 persist_canvas:<br/>Save files]
    
    Save --> Complete[⚙️ Temporal: Mark Complete]
    Complete --> Done[✅ Quote Generated]
    Done --> End([🎉 END])
    
    style Start fill:#4A90E2,color:#fff
    style Loop fill:#F5A623,color:#000
    style Validate fill:#50E3C2,color:#000
    style ConflictCheck fill:#BD10E0,color:#fff
    style V1 fill:#50E3C2,color:#000
    style V2 fill:#50E3C2,color:#000
    style FinalV fill:#50E3C2,color:#000
    style Detect fill:#BD10E0,color:#fff
    style Rerank fill:#FF6B6B,color:#fff
    style Search fill:#7ED321,color:#000
    style Expand fill:#7ED321,color:#000
    style Price fill:#7ED321,color:#000
    style Save fill:#7ED321,color:#000
    style Complete fill:#4A90E2,color:#fff
    style Done fill:#417505,color:#fff
    style End fill:#417505,color:#fff
```



## Validation

The system has been validated against the specification's test scenarios with **100% pass rate**. All configurations and pricing match expected results within ±$1 accuracy.

### Test Results Summary

**Pump Scenarios: 3/3 PASSED ✅**

| Scenario | Configuration | Expected Price | Actual Price | Status |
|----------|--------------|----------------|--------------|--------|
| 1. Small Budget | P100, 3HP, 230V_1ph, Packing | $1,412 | $1,412 | ✅ PASS |
| 2. Medium Low-Maintenance | P100, 5HP, 460V_3ph, Mechanical | $1,908 | $1,908 | ✅ PASS |
| 3. ATEX Environment | P200, 10HP, Mechanical, Stainless, ATEX | $4,332 | $4,332 | ✅ PASS |








## Future Enhancements

  ### __1. Upselling__

  - Intelligently suggest complementary products, upgrades, and bundles at optimal moments during quote process
  - Increase deal value by recommending spare parts, maintenance packages, and premium alternatives based on customer budget

  ### __2. Improved Conflict Resolution__

  - Show detailed trade-off comparisons including maintenance costs, energy consumption, and downtime risk to help customers make informed decisions
  - More intelligent conflict resolution

  ### __3. Cost Optimization Suggestions__

  - Automatically identify over-specified components and suggest cost-effective alternatives without sacrificing requirements
  - Recommend value engineering opportunities, material substitutions, and configuration tweaks to reduce total cost

  ### __4. AI-Powered Configuration Recommendations__

  - Leverage historical quote data and machine learning to predict optimal configurations from initial customer inputs
  - Provide proactive suggestions based on similar customer profiles, industry best practices, and constraint patterns
