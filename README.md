# CPQ Agent

A universal Configure-Price-Quote (CPQ) agent supporting multiple product types, orchestrated by Temporal workflows with OpenAI-powered conversation and intelligent conflict resolution.

## Overview

This project implements a production-ready CPQ system that:
- **Converses naturally** with buyers to gather requirements
- **Supports multiple products** (Pumps, Computers, and extensible to more)
- **Detects conflicts** proactively and suggests alternatives
- **Validates constraints** against complex business rules
- **Selects optimal configurations** using AI-powered recommendations
- **Generates detailed BOMs** with component-level pricing
- **Calculates pricing** with discount rules
- **Produces professional quotes** in JSON and Markdown formats
- **Maintains durable state** through Temporal workflows

## Architecture

```
┌─────────────────────────────────────────┐
│          CLI Entry Point                │
│   start_quote.py / demo.py              │
└────────────┬────────────────────────────┘
             │
             v
┌─────────────────────────────────────────┐
│       Product Catalog System            │
│   (Plugin Architecture)                 │
├─────────────────────────────────────────┤
│  • Pumps    • Computers  • [More...]   │
└────────────┬────────────────────────────┘
             │
             v
┌─────────────────────────────────────────┐
│    AI Agent (GPT-4o + Tool Calling)      │
├─────────────────────────────────────────┤
│  Tools: search_catalog, validate,       │
│         price_calc, bom_expand,         │
│         persist_canvas, review_options  │
└────────────┬────────────────────────────┘
             │
             v
┌─────────────────────────────────────────┐
│      Temporal Workflow Engine           │
│       (Durable Orchestration)           │
└────────────┬────────────────────────────┘
             │
             v
┌─────────────────────────────────────────┐
│       6 Sequential Activities           │
├─────────────────────────────────────────┤
│ 1. Collect Requirements                 │
│ 2. Select Configuration                 │
│ 3. Validate Constraints                 │
│ 4. Generate BOM & Pricing               │
│ 5. Generate Canvas                      │
│ 6. Persist Files                        │
└────────────┬────────────────────────────┘
             │
             v
┌─────────────────────────────────────────┐
│    Quote Files (runs/*.json, *.md)      │
│    + Conflict Resolution Data           │
└─────────────────────────────────────────┘
```

For detailed architecture decisions, see [ADR 0001](docs/adr/0001-use-agent-and-temporal.md).

## Tools Reference

The CPQ agent uses 5 core tools that encapsulate all business logic:

### 1. search_catalog

**Purpose:** Find matching pump configurations based on customer requirements.

**How It Works:**
- Input: Flow rate (GPM) and head pressure (feet)
- Searches `flow_head_map.csv` for configurations that can handle those specs
- Returns the most efficient match (lowest HP that meets requirements)
- Example: 40 GPM @ 60 ft → Returns P100 family, 3HP motor, IMP-100-S impeller

### 2. validate_constraints

**Purpose:** Enforce business rules to prevent invalid configurations.

**How It Works:**
- Checks 4 types of constraints:
  1. **Voltage limits**: 230V can only handle ≤3 HP, 460V requires ≥5 HP
  2. **Mount limits**: Close-coupled mounting limited to ≤7.5 HP
  3. **ATEX requirements**: If ATEX=true, MUST have all 5: Stainless + Mechanical seal + 460V + Base mount + ≥5HP
  4. **General rules**: Product-specific constraints from options.csv
- Returns valid/invalid with explanation of any violations

### 3. bom_expander

**Purpose:** Convert high-level configuration into detailed Bill of Materials with SKUs and prices.

**How It Works:**
- Input: Configuration (family, HP, material, seal type, etc.)
- Generates 8-9 line items:
  1. Pump casing (family + material specific)
  2. Impeller
  3. Motor (HP + voltage specific)
  4. Seal kit (type + material specific)
  5. Mount adapter
  6. Coupling
  7. Fasteners
  8. Paint/finish
  9. ATEX package (if required)
- Each item has SKU, description, quantity, unit price, extended price
- Uses `bom_rules.json` for all component mappings

### 4. price_calculator

**Purpose:** Calculate list price, discount, and final net price.

**How It Works:**
- Input: BOM from expander
- Sums all component extended prices → List price
- Applies discount (20% for pumps, 10% for computers)
- Returns: List total, discount %, net total, savings
- Example: $1,765 list - 20% discount = $1,412 net

### 5. persist_canvas

**Purpose:** Save quote in multiple formats for different audiences.

**How It Works:**
- Generates 3 outputs:
  1. **JSON** (`runs/quotes/json/`) - Machine-readable for systems
  2. **Markdown** (`runs/quotes/md/`) - Human-readable with tables
  3. **Conversation Log** (`runs/logs/`) - Full chat history with tool calls
- All files timestamped and linked by quote ID
- Organized folder structure for easy retrieval

## Workflow Activities

Temporal orchestrates the quote generation through 6 sequential activities:

1. **collect_requirements_activity** - Manages conversational AI loop to gather all customer requirements (GPM, head, voltage, material preferences, etc.)

2. **select_config_activity** - Uses product selector to generate and evaluate configuration candidates, identifying optimal and alternative options

3. **validate_activity** - Runs constraint validation to ensure selected configuration meets all business rules and detects conflicts

4. **price_and_bom_activity** - Expands configuration into detailed BOM with SKUs and calculates list price, discounts, and net price

5. **generate_canvas_activity** - Assembles complete quote canvas with customer info, configuration details, BOM, pricing, and rationale

6. **persist_activity** - Saves quote in multiple formats (JSON, Markdown, conversation log) to runs directory for customer delivery

These activities execute sequentially in Temporal, with each building on the previous step's output. Each activity has retry policies (3 attempts with exponential backoff) and timeouts configured (10 minutes for requirements gathering, 30 seconds for others).

## Quick Start

### 1. Prerequisites

- Python 3.11+
- Temporal CLI (`brew install temporal`)
- OpenAI API key

### 2. Installation

```bash
# Clone repository
git clone <repo-url>
cd cpq-agent

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Set up environment
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY
```

### 3. Start Temporal Server

In a separate terminal:

```bash
temporal server start-dev
```

This starts Temporal on `localhost:7233` with a web UI at `localhost:8233`.

### 4. Start Worker

In another terminal:

```bash
source venv/bin/activate
python src/workflows/worker.py
```

The worker listens on the `cpq-agents` task queue.

### 5. Run Demos

#### Quick Test (All Scenarios)
```bash
# Run all 5 test scenarios (Pumps + Computers)
python direct_demo.py

# Expected: 5/5 PASSED ✅
```

#### Interactive Mode (Smart AI Responses)
```bash
# Pumps - Automatic smart responses
python demo.py --auto --product pumps --scenario 1

# Computers - Automatic smart responses
python demo.py --auto --product computers --scenario 2

# Interactive mode - You type responses
python demo.py --interactive --product pumps --customer "Acme" --contact "John"
```

#### Temporal Workflow Mode (Durable Execution)

**Three Modes Available:**

```bash
# Quick mode - Pre-filled requirements (no conversation)
python demo_temporal.py --quick --product pumps --scenario 1

# Auto mode - AI-generated conversation → workflow
python demo_temporal.py --auto --product pumps --scenario 1 [--no-wait]

# Interactive mode - You type responses → workflow  
python demo_temporal.py --interactive --product pumps --customer "Acme" --contact "John"

# List available scenarios
python demo_temporal.py --list-scenarios --product pumps
```

**demo_temporal.py Flags:**
- `--product <type>` - Product type: `pumps` or `computers` (REQUIRED)
- **Mode Selection (choose one):**
  - `--quick` - Use pre-filled requirements (fastest)
  - `--auto` - AI conversation before workflow
  - `--interactive` - User types responses before workflow
- `--scenario <number>` - Required for `--quick` and `--auto` (1-4 for pumps, 1-3 for computers)
- `--customer <name>` - Required for `--interactive`
- `--contact <name>` - Required for `--interactive`
- `--no-wait` - Disable "Press Enter" prompts in `--auto` mode (for CI/CD)
- `--list-scenarios` - Display all available scenarios

**Mode Comparison:**
| Feature | Quick | Auto | Interactive |
|---------|-------|------|-------------|
| Conversation | None | AI-generated | User types |
| Speed | Fastest | Medium | Slowest |
| Use Case | CI/CD, Testing | Demos | Training |

**Key Differences - demo.py vs demo_temporal.py:**
| Feature | demo.py | demo_temporal.py |
|---------|---------|------------------|
| Execution | Direct Python | Temporal Workflow |
| State Management | In-memory | Durable (persisted) |
| Retries | Manual | Automatic (3 attempts) |
| Monitoring | Console logs | Temporal Web UI |
| Modes | Interactive + Auto | Quick + Auto + Interactive |
| Use Case | Development | Production/Reliability |


## Test Scenarios

### Pumps

#### Scenario 1: Small, Budget Pump
**Requirements:** 40 GPM @ 60 ft, Water, 230V 1-phase, Budget preference

**Expected:** P100, 3HP, 230V_1ph, Packing, CastIron - **$1,412 net** ✅

#### Scenario 2: Medium, Low Maintenance
**Requirements:** 75 GPM @ 100 ft, Water, 460V 3-phase, Low maintenance

**Expected:** P100, 5HP, 460V_3ph, Mechanical, CastIron - **$1,908 net** ✅

#### Scenario 3: ATEX Environment
**Requirements:** 120 GPM @ 150 ft, Hydrocarbon, ATEX certification

**Expected:** P200, 10HP, Mechanical, Stainless, ATEX - **$4,332 net** ✅

#### Scenario 4: Voltage Conflict (Demonstrates Trade-offs)
**Requirements:** 75 GPM @ 100 ft, 230V power (insufficient for 5HP)

**Conflict:** 230V limits to 3HP, may need upgrade to 460V
- **Option 1:** 3HP, 230V - $1,412 (within power constraints)
- **Option 2:** 5HP, 460V - $1,732 (requires electrical upgrade)

### Computers

#### Scenario 1: Budget Office
**Requirements:** Office work, Entry-level, $600 budget

**Expected:** Intel i3, Integrated GPU, 8GB RAM - **~$540 net** ✅

#### Scenario 2: Gaming Mid-Tier
**Requirements:** Gaming, Mid-performance, $1500 budget

**Expected:** Ryzen 5 7600, RTX 4060, 16GB RAM - **~$1,350 net** ✅

#### Scenario 3: Content Creation
**Requirements:** Content creation, High-performance, $3500 budget

**Expected:** Ryzen 9 7950X, RTX 4080, 64GB RAM - **~$2,880 net** ✅

#### Scenario 4: Performance Overkill (Demonstrates Cost Savings)
**Requirements:** Office work, High-performance, $2500 budget

**Conflict:** High-end overkill for office tasks
- **Option 1:** High-end - $2,880 (unnecessary expense)
- **Option 2:** Mid-tier - $742 (perfect, **saves $2,138!**) ✅


**Test Coverage:**
- Unit Tests: 54 tests
- Integration Tests: 7 tests
- E2E Scenarios: 5 scenarios (Pumps: 3, Computers: 2)
- **Total: 100% pass rate with ±$1 price accuracy**

## Project Structure

```
cpq-agent/
├── data/                        # Product catalogs and rules
│   ├── pumps/
│   │   ├── catalog.csv          # Pump families
│   │   ├── options.csv          # Configuration options
│   │   ├── flow_head_map.csv    # Flow/head recommendations
│   │   ├── bom_rules.json       # BOM component rules
│   │   └── pricing_rules.json   # Pricing rules
│   └── computers/
│       ├── catalog.csv          # Computer configurations
│       ├── component_specs.csv  # Component details
│       ├── bom_rules.json       # BOM rules
│       └── pricing_rules.json   # Pricing rules
├── src/
│   ├── agent/                   # AI agent logic
│   │   ├── cpq_agent.py         # OpenAI agent with tools
│   │   ├── selection_logic.py   # Conflict detection
│   │   ├── product_catalog.py   # Multi-product system
│   │   └── product_config.py    # Product plugin configs
│   ├── products/                # Product-specific modules
│   │   ├── pumps/
│   │   │   ├── config.yaml      # Pump configuration
│   │   │   └── logic/selection.py
│   │   └── computers/
│   │       ├── config.yaml      # Computer configuration
│   │       └── logic/selection.py
│   ├── cli/                     # Command-line interface
│   │   └── start_quote.py       # Temporal workflow CLI
│   ├── tools/                   # Business logic tools
│   │   ├── search_catalog.py
│   │   ├── validate_constraints.py
│   │   ├── bom_expander.py
│   │   ├── price_calculator.py
│   │   └── persist_canvas.py
│   ├── workflows/               # Temporal workflows
│   │   ├── activities.py        # 6 workflow activities
│   │   ├── quote_workflow.py    # Main QuoteWorkflow
│   │   └── worker.py            # Workflow worker
│   └── utils/
│       └── data_loader.py       # Data file loading
├── tests/                       # Test suite (61 tests)
│   ├── test_data_loading.py
│   ├── test_tools.py
│   ├── test_agent.py
│   ├── test_workflow.py
│   └── test_e2e_scenarios.py    # End-to-end validation
├── runs/                        # Generated quotes
├── docs/
│   └── adr/
│       └── 0001-use-agent-and-temporal.md  # Architecture decisions
├── demo.py                      # Smart demo with AI responses
├── direct_demo.py               # Quick test runner
├── requirements.txt
└── README.md
```

## Business Rules

### Pumps

**Configuration Selection:**
1. **Flow/Head Mapping:** Uses `flow_head_map.csv` to select family, HP, impeller
2. **Material:** CastIron default; Stainless for ATEX/corrosive
3. **Seal Type:** Packing for budget; Mechanical for low maintenance
4. **Mount:** CloseCoupled if HP ≤ 7.5; Base if HP > 7.5
5. **Voltage:** 230V_1ph requires HP ≤ 3; 460V_3ph requires HP ≥ 5

**Constraints:**
- **230V_1ph:** HP ≤ 3
- **460V_3ph:** HP ≥ 5  
- **CloseCoupled:** HP ≤ 7.5
- **ATEX:** Requires Stainless + Mechanical + 460V_3ph + Base + HP ≥ 5

### Computers

**Configuration Selection:**
1. **Usage/Performance Mapping:** Uses catalog to select CPU, GPU, RAM
2. **Conflicts:** Detects gaming+entry (too weak) or office+high (overkill)
3. **Form Factor:** Tower, Compact, or Mini
4. **Storage:** NVMe (fast) or SATA (budget)
5. **RGB:** Optional aesthetic feature

**Conflict Detection:**
- **Gaming + Entry:** Warns about poor performance (30-45 FPS vs 90-120 FPS)
- **Office + High/Extreme:** Warns about cost waste (save $800-2000)
- **Budget Constraints:** Suggests alternatives within budget

### Pricing

- **List Price:** Sum of all BOM component prices
- **Discount:** Default 20% (configurable per product)
- **Net Price:** List Price × (1 - Discount%)


**Bonus Features :**
- ⭐ Multi-product support (Pumps + Computers)
- ⭐ Conflict resolution with trade-off analysis
- ⭐ AI-powered candidate re-ranking
- ⭐ Smart warning management
- ⭐ Enhanced user experience

See [ADR 0001](docs/adr/0001-use-agent-and-temporal.md) for detailed architecture decisions.


## Monitoring

### Temporal Web UI

Access at `http://localhost:8233` to:
- View workflow executions
- Inspect activity results
- Debug failures
- Review execution history
- Monitor worker status

### Logs

- **Worker logs:** Console output from `worker.py`
- **Activity logs:** Detailed execution per activity
- **Workflow logs:** High-level progression
- **Agent logs:** Tool calls and decisions

## Troubleshooting

### "Connection refused" error
```bash
# Ensure Temporal server is running
temporal server start-dev
```

### "No worker found" error
```bash
# Ensure worker is running
python src/workflows/worker.py
```

### "OpenAI API key not found"
```bash
# Check .env file
cat .env | grep OPENAI_API_KEY

# Verify it's set
python -c "import os; from dotenv import load_dotenv; load_dotenv(); print('Key:', os.getenv('OPENAI_API_KEY')[:10] + '...')"
```

### Tests failing
```bash
# Reinstall dependencies
pip install -r requirements.txt

# Check data files exist
ls -la data/pumps/ data/computers/

# Run tests with verbose output
pytest tests/ -vv
```

### Demo scenarios not working
```bash
# Quick validation
python direct_demo.py

# If failures, check:
# 1. Data files present
# 2. OpenAI API key set
# 3. No syntax errors in product configs
```

## Development

### Adding New Product Types

1. **Create product directory:**
   ```bash
   mkdir -p src/products/newproduct/logic
   mkdir data/newproduct
   ```

2. **Add product config** (`src/products/newproduct/config.yaml`):
   ```yaml
   product_id: "newproduct"
   display_name: "New Product"
   description: "Description here"
   requirements:
     - name: "attribute1"
       type: "number"
       required: true
   ```

3. **Implement selection logic** (`src/products/newproduct/logic/selection.py`):
   ```python
   class NewProductSelector:
       def select_configuration(self, requirements):
           # Your logic here
           pass
   ```

4. **Add catalog data** (`data/newproduct/catalog.csv`)

5. **Register in catalog** (automatic via `ProductCatalog`)

6. **Add tests** (`tests/test_newproduct.py`)

### Adding New Tools

1. Define tool in `src/tools/newtool.py`
2. Register in `src/agent/cpq_agent.py`
3. Add tests in `tests/test_tools.py`
4. Update documentation

### Modifying Business Rules

1. Update logic in `src/products/{product}/logic/selection.py`
2. Update constraints in `src/tools/validate_constraints.py`
3. Add/update tests
4. Run full test suite
5. Update documentation
