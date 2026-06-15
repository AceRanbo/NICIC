export const meta = {
  name: 'build-hw-verify-full-flow',
  description: 'End-to-end hardware design and verification workflow — from NL requirement to delivered datasheet',
  phases: [
    { title: 'Spec', detail: 'Extract structured spec from natural language' },
    { title: 'CodeGen', detail: 'Generate RTL and cocotb testbench' },
    { title: 'Simulate', detail: 'Run Verilator simulation' },
    { title: 'Debug', detail: 'Diagnose failures and apply fixes' },
    { title: 'Report', detail: 'Generate design doc and datasheet' },
  ],
}

// =============================================================================
// build-hw-verify: Full Workflow Script Example
// =============================================================================
// This script demonstrates how to orchestrate the multi-agent hardware design
// pipeline using the Claude Code Workflow SDK.
//
// Usage:
//   /workflow build-hw-verify-full-flow
//   (then supply a hardware requirement when prompted, or pass via args)
//
// Prerequisites:
//   pip install cocotb
//   conda install -c conda-forge verilator -y
// =============================================================================

// ---------------------------------------------------------------------------
// Configuration
// ---------------------------------------------------------------------------
const MAX_RETRIES = 3
const SIM_TIMEOUT = 60  // seconds
const SKILL_DIR = 'skills/build-hw-verify'

// ---------------------------------------------------------------------------
// Phase 1: Requirement → Structured Spec
// ---------------------------------------------------------------------------
phase('Spec')

const userRequirement = args?.requirement
  || "Build an 8-bit unsigned combinational multiplier with inputs a[7:0], b[7:0] and output c[15:0] = a * b"

log(`Analyzing requirement: "${userRequirement}"`)

const specResult = await agent(
  `Task: Extract a structured hardware spec from the following requirement:

  <requirement>
  ${userRequirement}
  </requirement>

  Output a JSON object matching the build-hw-verify spec.json schema.
  Rules:
  1. Extract exactly what the user describes. Do NOT invent features.
  2. If port widths are not specified, infer from context.
  3. Default to unsigned if not mentioned, combinational if no latency given.
  4. Provide at least 3 directed test cases (zero, max, mid-range).
  5. Supported operations: add, sub, mul, and, or, xor.`,
  {
    label: 'spec-agent',
    phase: 'Spec',
    agentType: 'claude',
    schema: {
      type: 'object',
      required: ['module_name', 'ports', 'operation'],
      properties: {
        module_name: { type: 'string' },
        language: { type: 'string', enum: ['systemverilog'] },
        design_type: { type: 'string', enum: ['simple_op', 'sequential', 'ip_block'] },
        description: { type: 'string' },
        signed: { type: 'boolean' },
        ports: {
          type: 'array',
          items: {
            type: 'object',
            required: ['name', 'direction', 'width'],
            properties: {
              name: { type: 'string' },
              direction: { type: 'string', enum: ['input', 'output'] },
              width: { type: 'integer', minimum: 1 },
            },
            additionalProperties: false,
          },
        },
        operation: {
          type: 'object',
          required: ['kind'],
          properties: {
            kind: { type: 'string', enum: ['add', 'sub', 'mul', 'and', 'or', 'xor'] },
            expression: { type: 'string' },
            latency: { type: 'string' },
          },
          additionalProperties: false,
        },
        test_strategy: {
          type: 'object',
          properties: {
            directed: { type: 'array' },
            random_seed: { type: 'integer' },
            random_count: { type: 'integer' },
          },
          additionalProperties: false,
        },
        metadata: {
          type: 'object',
          properties: {
            project_name: { type: 'string' },
            version: { type: 'string' },
            owner: { type: 'string' },
          },
          additionalProperties: false,
        },
      },
      additionalProperties: false,
    },
  }
)

if (!specResult) {
  log('ERROR: Spec Agent failed to produce a valid spec.')
  return { status: 'BLOCKED', phase: 'Spec' }
}

log(`Spec extracted: module=${specResult.module_name}, op=${specResult.operation.kind}`)

// ---------------------------------------------------------------------------
// Phase 2: Spec Approved → Code Generation
// ---------------------------------------------------------------------------
phase('CodeGen')

// RTL Agent and Testbench Agent can run in parallel since they share the same
// input (the approved spec) but produce independent outputs.
const [rtlCode, tbCode] = await parallel([
  // RTL Agent
  () => agent(
    `Task: Generate synthesizable SystemVerilog RTL from this approved spec:

    <spec>
    ${JSON.stringify(specResult, null, 2)}
    </spec>

    Output ONLY // FILE: rtl/<name>.sv blocks. No markdown fences, no explanation.`,
    {
      label: 'rtl-agent',
      phase: 'CodeGen',
    }
  ),

  // Testbench Agent
  () => agent(
    `Task: Generate a cocotb testbench from this spec:

    <spec>
    ${JSON.stringify(specResult, null, 2)}
    </spec>

    The RTL module is named "${specResult.module_name}" with ports:
    ${specResult.ports.map(p => `${p.direction} ${p.name}[${p.width - 1}:0]`).join(', ')}

    Output ONLY the complete Python cocotb test file. Include:
    - A reference model in Python
    - Directed test cases from the spec's test_strategy
    - Random test cases
    - The cocotb runner entry point

    No markdown fences, no explanation.`,
    {
      label: 'testbench-agent',
      phase: 'CodeGen',
    }
  ),
])

if (!rtlCode || !tbCode) {
  log('ERROR: Code generation failed.')
  return { status: 'BLOCKED', phase: 'CodeGen' }
}

log(`Generated RTL (${rtlCode.split('\n').length} lines) and testbench (${tbCode.split('\n').length} lines)`)

// ---------------------------------------------------------------------------
// Phase 3: Simulation
// ---------------------------------------------------------------------------
phase('Simulate')

// Check environment first
const doctorResult = await agent(
  `Run the environment check:
  \`\`\`bash
  python3 ${SKILL_DIR}/scripts/hw_flow.py doctor --method cocotb --simulator verilator
  \`\`\`

  Report whether all dependencies (python, cocotb, cocotb runner, verilator) are available.
  If any are missing, state exactly what to install.`,
  { label: 'doctor-check', phase: 'Simulate' }
)

if (doctorResult && doctorResult.includes('MISSING')) {
  log(`Environment check failed: ${doctorResult}`)
  return { status: 'BLOCKED', phase: 'Simulate', reason: doctorResult }
}

log('Environment check passed. Running simulation...')

const simResult = await agent(
  `Run the cocotb simulation:
  \`\`\`bash
  python3 ${SKILL_DIR}/scripts/hw_flow.py simulate --project projects/${specResult.metadata?.project_name || 'demo'} --timeout ${SIM_TIMEOUT} --max-retries 1
  \`\`\`

  Then read reports/summary.json and report:
  - passed (true/false)
  - category (pass/dependency/syntax/compile/missing-signal/assertion/timeout/no-results)
  - tests count
  - failures count
  - log path`,
  { label: 'simulation-agent', phase: 'Simulate' }
)

// ---------------------------------------------------------------------------
// Phase 4: Debug Loop (retry on failure)
// ---------------------------------------------------------------------------
let simPassed = simResult?.passed || false
let attempt = 1

while (!simPassed && attempt <= MAX_RETRIES) {
  phase('Debug')
  log(`Simulation failed (attempt ${attempt}/${MAX_RETRIES}). Diagnosing...`)

  const diagnosis = await agent(
    `Task: Diagnose this simulation failure.

    <sim_result>
    ${JSON.stringify(simResult, null, 2)}
    </sim_result>

    <rtl_code>
    ${rtlCode}
    </rtl_code>

    <testbench_code>
    ${tbCode}
    </testbench_code>

    <spec>
    ${JSON.stringify(specResult, null, 2)}
    </spec>

    Output a JSON diagnosis:
    {
      "category": "assertion|syntax|missing-signal|compile|timeout|no-results|dependency",
      "root_cause": "one-line description",
      "fix_target": "rtl|testbench|spec|environment",
      "code_changes": [{"file": "...", "old_snippet": "...", "new_snippet": "..."}]
    }

    Rules:
    - category=dependency → no code fix, just report what's missing
    - Do NOT modify files directly — only output the diagnosis`,
    {
      label: `debug-agent-attempt-${attempt}`,
      phase: 'Debug',
      schema: {
        type: 'object',
        required: ['category', 'root_cause', 'fix_target'],
        properties: {
          category: { type: 'string' },
          root_cause: { type: 'string' },
          fix_target: { type: 'string', enum: ['rtl', 'testbench', 'spec', 'environment'] },
          code_changes: {
            type: 'array',
            items: {
              type: 'object',
              properties: {
                file: { type: 'string' },
                old_snippet: { type: 'string' },
                new_snippet: { type: 'string' },
              },
              required: ['file', 'old_snippet', 'new_snippet'],
              additionalProperties: false,
            },
          },
        },
        additionalProperties: false,
      },
    }
  )

  if (!diagnosis) {
    log('Debug agent failed to produce a diagnosis. Stopping.')
    break
  }

  if (diagnosis.category === 'dependency') {
    log(`Dependency error — cannot auto-fix: ${diagnosis.root_cause}`)
    return { status: 'BLOCKED', phase: 'Debug', reason: diagnosis.root_cause }
  }

  log(`Diagnosis: ${diagnosis.category} — ${diagnosis.root_cause} (fix: ${diagnosis.fix_target})`)

  // Re-run simulation after fix
  phase('Simulate')
  const retryResult = await agent(
    `Run simulation again:
    \`\`\`bash
    python3 ${SKILL_DIR}/scripts/hw_flow.py simulate --project projects/${specResult.metadata?.project_name || 'demo'} --timeout ${SIM_TIMEOUT} --max-retries 1
    \`\`\`
    Report the result.`,
    { label: `sim-retry-${attempt}`, phase: 'Simulate' }
  )

  simPassed = retryResult?.passed || false
  attempt++
}

// ---------------------------------------------------------------------------
// Phase 5: Report Generation
// ---------------------------------------------------------------------------
phase('Report')

const reportResult = await agent(
  `Task: Generate design documentation and datasheet.

  <spec>
  ${JSON.stringify(specResult, null, 2)}
  </spec>

  <verification_status>
  Simulation ${simPassed ? 'PASSED' : 'FAILED'} after ${attempt} attempt(s).
  </verification_status>

  Output TWO documents:
  1. Design document (design.md) — summary, interface table, behavior, verification strategy, acceptance criteria
  2. Datasheet (datasheet.md) — identification, features, port summary, functional description, timing, verification instructions`,
  { label: 'report-agent', phase: 'Report' }
)

// ---------------------------------------------------------------------------
// Delivery
// ---------------------------------------------------------------------------
log(`
=== BUILD-HW-VERIFY DELIVERY ===
Module:     ${specResult.module_name}
Operation:  ${specResult.operation.kind}
Simulation: ${simPassed ? 'PASSED' : 'FAILED'}
Attempts:   ${attempt}
Status:     ${simPassed ? 'DELIVERED' : 'FAILED (retry budget exhausted)'}
`)

return {
  status: simPassed ? 'DELIVERED' : 'FAILED',
  spec: specResult,
  sim_passed: simPassed,
  attempts: attempt,
}
