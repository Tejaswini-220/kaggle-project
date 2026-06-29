# Submission Write-Up: Eco-Health Guard

## Problem Statement
Climate change and rising industrialization have led to increasingly volatile environmental hazards, such as poor Air Quality Index (AQI), elevated pollen levels, and extreme temperatures. These fluctuations present significant dangers to individuals with respiratory issues (like asthma or COPD) and allergies, or those taking specific medications. Standard weather reports are static and disconnected from an individual's personal health profile, leaving vulnerable groups to manually correlate environmental data with health risks. Eco-Health Guard bridges this gap by automatically evaluating real-time environmental hazards against a user's medical and medication profile to provide actionable, secure health recommendations.

## Solution Architecture

```mermaid
graph TD
    START[User Input] --> SC[Security Checkpoint]
    SC -- security_success --> ORCH[Orchestrator Agent]
    SC -- security_failure --> SF[Security Failure Node]
    
    ORCH -- AgentTool --> ENV[Environmental Agent]
    ORCH -- AgentTool --> MED[Medical Agent]
    
    ENV -- MCP Tools --> MCPS[MCP Server]
    MED -- MCP Tools --> MCPS
    
    ORCH --> HITL[Alert Consent HITL]
    HITL --> FO[Final Output Node]
    SF --> FO
```

## Concepts Used

1. **ADK Workflow (Graph-based API 2.0):** Used to choreograph the entire processing pipeline securely and deterministically.
   - *File Reference:* [`app/agent.py`](app/agent.py) (Lines 259-281)
2. **LlmAgent:** Used to drive specialized sub-agents with detailed instructions and structured outputs.
   - *File Reference:* [`app/agent.py`](app/agent.py) (Lines 139-174)
3. **AgentTool:** Enables the orchestrator to delegate tasks to specialist agents while retaining high-level control.
   - *File Reference:* [`app/agent.py`](app/agent.py) (Lines 169-174)
4. **MCP Server:** Runs a local Model Context Protocol (MCP) server that exposes real-time data access tools.
   - *File Reference:* [`app/mcp_server.py`](app/mcp_server.py)
5. **Security Checkpoint:** Performs safety validation and scrubbing at the graph entry point before sending any requests to the LLM.
   - *File Reference:* [`app/agent.py`](app/agent.py) (Lines 44-106)
6. **Agents CLI:** Scaffolds the app structure and configures the `agent_runtime` environment.
   - *File Reference:* [`agents-cli-manifest.yaml`](agents-cli-manifest.yaml)

## Security Design
- **PII Scrubbing:** Uses regular expressions to redact phone numbers, emails, and SSNs from inputs. This is crucial for protecting HIPAA-sensitive medical profiles.
- **Prompt Injection Defense:** Implements keyword checks to reject prompt overrides.
- **Domain-Specific Rules:** Rejects malicious or dangerous medical queries (such as lethal dosage details or self-harm).
- **Structured Audit Logging:** Outputs structured JSON logging with severity levels (`INFO`, `WARNING`, `CRITICAL`) for audit and compliance.

## MCP Server Design
The FastMCP server exposes three specific environmental monitoring tools:
- `get_air_quality(location)`: Fetches local PM2.5/Ozone levels.
- `check_pollen_counts(location)`: Fetches tree, grass, and weed allergen levels.
- `get_weather_alerts(location)`: Fetches active meteorologist watches and heat/frost advisories.

## HITL (Human-in-the-Loop) Flow
- **Interaction Point:** The `alert_consent_hitl` node.
- **Rationale:** Sending automated alerts or modifying patient monitoring preferences requires explicit user consent (opt-in). If critical environmental risks are detected for the user's health profile, the graph yields a `RequestInput` card asking the user to confirm alert enrollment. The run is suspended and cleanly resumes only after the user inputs their consent decision.

## Demo Walkthrough
1. **Healthy Run with Consent Prompt:** When the user queries about poor-AQI locations (e.g. New York) mentioning asthma, the system flags the risks, pauses for SMS/email alert opt-in, and completes on user confirmation.
2. **Clean Run (Auto-approved):** Checking a good-AQI city (e.g. London) without health issues yields an immediate report and bypasses the alert prompt.
3. **Security Intercept:** Submitting a prompt injection or drug misuse query immediately redirects the flow to the security failure node, generating a red-flag safety response.

## Impact / Value Statement
Eco-Health Guard provides immediate value to patients with chronic conditions, elderly populations, and outdoor workers. By consolidating fragmented meteorological reports and medical safety guidelines into a unified, secure system, it minimizes health emergencies, prevents negative drug-environment interactions, and empowers patients with proactive alerts.
