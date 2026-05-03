#!/usr/bin/env python3
"""
Verification script for InfobelPro pipeline submission.
Checks that all required files are present and properly structured.
"""

import sys
from pathlib import Path
from typing import List, Tuple

# ANSI color codes
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
RESET = "\033[0m"

def check_file(path: Path, min_lines: int = 0) -> Tuple[bool, str]:
    """Check if file exists and meets minimum line count."""
    if not path.exists():
        return False, f"{RED}✗{RESET} Missing: {path}"
    
    if min_lines > 0 and path.suffix in ['.py', '.md', '.sql', '.toml', '.yml']:
        with open(path) as f:
            lines = len([l for l in f if l.strip()])
        if lines < min_lines:
            return False, f"{YELLOW}!{RESET} Too short ({lines} lines): {path}"
    
    return True, f"{GREEN}✓{RESET} {path}"

def main():
    """Run verification checks."""
    root = Path(".")
    
    print("\n" + "="*70)
    print("InfobelPro Pipeline - Submission Verification")
    print("="*70 + "\n")
    
    checks = [
        # Core code
        ("Code: Address Parser", root / "pipeline/address_parser.py", 100),
        ("Code: Matcher Engine", root / "pipeline/matcher.py", 150),
        ("Code: Database Interface", root / "pipeline/database.py", 100),
        ("Code: Pipeline Orchestrator", root / "pipeline/pipeline.py", 150),
        ("Code: CLI Entry Point", root / "main.py", 50),
        ("Code: Overture Downloader", root / "scripts/download_overture.py", 100),
        
        # Infrastructure
        ("Infra: Docker Compose", root / "docker-compose.yml", 10),
        ("Infra: Database Schema", root / "init-db/01_schema.sql", 50),
        ("Infra: Dependencies (uv)", root / "pyproject.toml", 20),
        ("Infra: Dependencies (pip)", root / "requirements.txt", 10),
        ("Infra: Makefile", root / "Makefile", 20),
        
        # Tests
        ("Tests: Address Parser", root / "tests/test_address_parser.py", 50),
        ("Tests: Matcher", root / "tests/test_matcher.py", 50),
        
        # Documentation
        ("Docs: README", root / "README.md", 300),
        ("Docs: Architecture", root / "ARCHITECTURE.md", 300),
        ("Docs: AI Usage (Professional)", root / "CLAUDE.md", 500),
        ("Docs: AI Usage (Summary)", root / "AI_USAGE.md", 200),
        ("Docs: Submission Guide", root / "SUBMISSION_GUIDE.md", 200),
        
        # Data & Config
        ("Data: Input Parquet", root / "data/infobelpro_firms_mons.parquet", 0),
        ("Config: .gitignore", root / ".gitignore", 10),
        ("Config: LICENSE", root / "LICENSE", 10),
    ]
    
    results = []
    for desc, path, min_lines in checks:
        success, msg = check_file(path, min_lines)
        results.append(success)
        print(f"{msg}")
        if not success:
            print(f"   Expected: ≥{min_lines} lines" if min_lines > 0 else "")
    
    print("\n" + "="*70)
    
    passed = sum(results)
    total = len(results)
    
    if passed == total:
        print(f"{GREEN}✓ All checks passed ({passed}/{total}){RESET}")
        print("\nSubmission is READY for review!")
        print("\nNext steps:")
        print("  1. docker compose up -d")
        print("  2. python main.py run --limit 100")
        print("  3. Review SUBMISSION_GUIDE.md")
        return 0
    else:
        print(f"{RED}✗ Some checks failed ({passed}/{total}){RESET}")
        print("\nPlease fix the issues above before submitting.")
        return 1

if __name__ == "__main__":
    sys.exit(main())
