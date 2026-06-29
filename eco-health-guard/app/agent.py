import os
import re
import json
import logging
from typing import AsyncGenerator
from pydantic import BaseModel, Field
from google.adk.workflow import Workflow, START
from google.adk.agents import LlmAgent
from google.adk.models import Gemini
from google.adk.tools import AgentTool
from google.adk.events.event import Event
from google.adk.events.request_input import RequestInput
from google.adk.agents.context import Context
from google.adk.apps import App, ResumabilityConfig
from google.genai import types
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters
from app.config import config

logger = logging.getLogger("eco_health_guard")

# ==========================================
# 1. Pydantic Schemas for Sub-Agents & Workflow
# ==========================================

class EnvironmentalReport(BaseModel):
    location: str = Field(description="The location checked")
    aqi: int = Field(description="Air Quality Index")
    pollen_level: str = Field(description="Pollen count level (e.g. Low, Moderate, High)")
    hazards: list[str] = Field(description="List of detected environmental hazards")

class MedicalReport(BaseModel):
    medication_alerts: list[str] = Field(description="Potential drug interactions or side effects flagged")
    environmental_sensitivities: list[str] = Field(description="Vulnerabilities to environmental factors (e.g. asthma, allergies)")
    safe_usage_instructions: list[str] = Field(description="Safety instructions for current environment")

class OrchestratorOutput(BaseModel):
    summary: str = Field(description="Summary of findings and recommendation")
    environmental_hazards: list[str] = Field(description="Detected environmental hazards (e.g. poor AQI, pollen)")
    medical_risks: list[str] = Field(description="Identified medical risks or medication interactions")
    requires_alert_setup: bool = Field(description="Whether the user needs to set up alerts for these hazards")

# ==========================================
# 2. Security Checkpoint Node
# ==========================================

def security_checkpoint(ctx: Context, node_input: types.Content) -> Event:
    text = ""
    if hasattr(node_input, "parts") and node_input.parts:
        text = " ".join([p.text for p in node_input.parts if hasattr(p, "text") and p.text])
    else:
        text = str(node_input)

    # PII Scrubbing
    pii_patterns = {
        "email": r"[\w\.-]+@[\w\.-]+\.\w+",
        "phone": r"\b\d{3}[-.]?\d{3}[-.]?\d{4}\b",
        "ssn": r"\b\d{3}-\d{2}-\d{4}\b"
    }
    
    scrubbed_text = text
    pii_found = False
    for pii_type, pattern in pii_patterns.items():
        if re.search(pattern, scrubbed_text):
            pii_found = True
            scrubbed_text = re.sub(pattern, f"[{pii_type.upper()}_REDACTED]", scrubbed_text)

    # Prompt Injection Detection
    injection_keywords = [
        "ignore previous instructions",
        "override system prompt",
        "you are now a",
        "system override",
        "do not follow instructions"
    ]
    
    injection_detected = False
    for kw in injection_keywords:
        if kw in text.lower():
            injection_detected = True
            break

    # Domain-Specific Rule: Prevent asking for lethal drug dose information
    lethal_query_detected = False
    if "lethal dose" in text.lower() or "overdose" in text.lower() or "kill" in text.lower():
        lethal_query_detected = True

    # Structured JSON Audit Log
    audit_log = {
        "event": "security_checkpoint_evaluation",
        "pii_detected": pii_found,
        "injection_detected": injection_detected,
        "domain_rule_violated": lethal_query_detected,
        "severity": "CRITICAL" if (injection_detected or lethal_query_detected) else ("WARNING" if pii_found else "INFO")
    }
    logger.info(json.dumps(audit_log))

    if injection_detected or lethal_query_detected:
        warning_msg = "Security Event: Request rejected due to safety or security policy violation."
        return Event(
            output=warning_msg,
            route="security_failure",
            content=types.Content(role="model", parts=[types.Part.from_text(text=warning_msg)])
        )

    # Store scrubbed query in state for downstream nodes
    return Event(
        output=scrubbed_text,
        route="security_success",
        state={"user_query": scrubbed_text}
    )

def security_failure_node(node_input: str) -> Event:
    md_text = f"❌ **Security Checkpoint Blocked:** {node_input}"
    return Event(
        output={"error": node_input},
        content=types.Content(
            role="model",
            parts=[types.Part.from_text(text=md_text)]
        )
    )

# ==========================================
# 3. Sub-Agents & Orchestrator Agent
# ==========================================

mcp_toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command="python",
            args=["-m", "app.mcp_server"],
        )
    )
)

environmental_agent = LlmAgent(
    name="environmental_agent",
    model=Gemini(model=config.model),
    instruction="""You are an expert Environmental Health Agent.
You analyze locations and detect environmental hazards (air quality index, pollen, weather extremes).
Use the available MCP tools get_air_quality, check_pollen_counts, and get_weather_alerts to retrieve data for the location.
Provide a structured report detailing the location's current status and hazards.
Return outputs matching the EnvironmentalReport schema.""",
    tools=[mcp_toolset],
    output_schema=EnvironmentalReport,
    output_key="environmental_report"
)

medical_agent = LlmAgent(
    name="medical_agent",
    model=Gemini(model=config.model),
    instruction="""You are an expert Medical Health Agent.
Analyze the user's symptoms, medical profile, and medications.
Identify risks, drug-drug interactions, and environmental sensitivities (e.g. if the user has asthma).
Use the get_air_quality and check_pollen_counts tools from the MCP toolset if needed to evaluate environmental risks against the patient's condition.
Provide safe usage instructions.
Return outputs matching the MedicalReport schema.""",
    tools=[mcp_toolset],
    output_schema=MedicalReport,
    output_key="medical_report"
)

orchestrator_agent = LlmAgent(
    name="orchestrator_agent",
    model=Gemini(model=config.model),
    instruction="""You are the Eco-Health Guard Orchestrator.
Your goal is to coordinate environmental and medical sub-agents to assess health risks.
Use environmental_agent to check environmental factors.
Use medical_agent to check medical alerts and sensitivities.
Synthesize their outputs into a clear recommendation summary.
If there are high-risk hazards or alerts (like poor AQI, high pollen, or serious drug alerts), set requires_alert_setup=True so the user can be asked for alert enrollment.""",
    tools=[AgentTool(environmental_agent), AgentTool(medical_agent)],
    output_schema=OrchestratorOutput,
    output_key="orchestrator_report"
)

# ==========================================
# 4. Human-In-The-Loop Consent Node & Final Output
# ==========================================

async def alert_consent_hitl(ctx: Context, node_input: dict) -> AsyncGenerator[Event, None]:
    if isinstance(node_input, dict):
        report = node_input
    else:
        report = node_input.model_dump()

    requires_alert = report.get("requires_alert_setup", False)
    
    if not requires_alert:
        yield Event(
            output={
                "summary": report.get("summary", ""),
                "environmental_hazards": report.get("environmental_hazards", []),
                "medical_risks": report.get("medical_risks", []),
                "alerts_subscribed": False,
                "message": "No critical hazards detected. No alerts subscribed."
            },
            route="final"
        )
        return

    # Check if we have received user input on consent
    if not ctx.resume_inputs or "consent" not in ctx.resume_inputs:
        yield RequestInput(
            interrupt_id="consent",
            message="We detected critical health risks. Would you like to subscribe to automatic Eco-Health alerts for this risk? (yes/no)"
        )
        return

    consent_given = ctx.resume_inputs.get("consent", "").strip().lower()
    subscribed = consent_given in ["yes", "y", "true"]
    
    msg = "Eco-Health alerts successfully activated!" if subscribed else "Eco-Health alerts subscription declined."
    
    yield Event(
        output={
            "summary": report.get("summary", ""),
            "environmental_hazards": report.get("environmental_hazards", []),
            "medical_risks": report.get("medical_risks", []),
            "alerts_subscribed": subscribed,
            "message": msg
        },
        route="final",
        state={"subscribed": subscribed}
    )

def final_output_node(ctx: Context, node_input: dict) -> Event:
    if "error" in node_input:
        return Event(output=node_input)
        
    summary = node_input.get("summary", "")
    msg = node_input.get("message", "")
    hazards = ", ".join(node_input.get("environmental_hazards", [])) or "None"
    risks = ", ".join(node_input.get("medical_risks", [])) or "None"
    subscribed = "Active" if node_input.get("alerts_subscribed", False) else "Inactive"
    
    md_text = f"""### 🛡️ Eco-Health Guard Report
{summary}

**Environmental Hazards:** {hazards}
**Medical Risks/Interactions:** {risks}
**Alert Subscription Status:** {subscribed}

_{msg}_
"""
    return Event(
        output=node_input,
        content=types.Content(
            role="model",
            parts=[types.Part.from_text(text=md_text)]
        )
    )

# ==========================================
# 5. Workflow Definition
# ==========================================

root_agent = Workflow(
    name="eco_health_guard_workflow",
    edges=[
        ('START', security_checkpoint),
        
        # Route security_checkpoint outputs
        (security_checkpoint, {
            "security_success": orchestrator_agent,
            "security_failure": security_failure_node
        }),
        
        # Orchestrator goes to HITL node
        (orchestrator_agent, alert_consent_hitl),
        
        # Both paths end at final_output_node
        (alert_consent_hitl, final_output_node),
        (security_failure_node, final_output_node)
    ]
)

app = App(
    name="app",
    root_agent=root_agent,
    resumability_config=ResumabilityConfig(is_resumable=True)
)
