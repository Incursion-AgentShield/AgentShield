import os
import tempfile

os.environ["AGENTSHIELD_DATA_DIR"] = tempfile.mkdtemp()
os.environ.setdefault("AGENTSHIELD_AGENT_PROVIDER", "mock")
os.environ["AGENTSHIELD_AGENT_PROVIDER"] = "mock"
os.environ["AGENTSHIELD_SECURITY_PROVIDER"] = "mock"
os.environ["GROQ_API_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""
