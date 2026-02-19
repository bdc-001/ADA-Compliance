"""
ComplianceGuard - Run Script
Start the server with: python run.py
"""
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    import uvicorn

    # Create required directories
    os.makedirs("./screenshots", exist_ok=True)
    os.makedirs("./reports", exist_ok=True)

    print("=" * 60)
    print("  🛡️  ComplianceGuard - Multi-Agent ADA Compliance System")
    print("  Version 2.0 | 4-Agent Architecture")
    print("=" * 60)
    print()
    print("  Agents:")
    print("    🔍 Agent A: The Scout (Playwright)")
    print("    ⚖️  Agent B: The Auditor (WCAG Engine)")
    print("    🔧 Agent C: The Engineer (Code Fixer)")
    print("    📝 Agent D: The Closer (Report Generator)")
    print()
    print("  Dashboard: http://localhost:8000")
    print("  API Docs:  http://localhost:8000/docs")
    print()
    print("=" * 60)

    uvicorn.run(
        "backend.server:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )
