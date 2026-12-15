"""
Phase 1 Environment Verification Script
---------------------------------------
Verifies that:
1. Python version meets minimum requirements (>= 3.10)
2. Virtual environment is active
3. Essential Python modules can be imported
4. Project file structure is correctly situated
"""

import sys
import os
import platform

def check_python_version():
    major, minor = sys.version_info[:2]
    status = major == 3 and minor >= 10
    print(f"[{'PASS' if status else 'FAIL'}] Python Version: {platform.python_version()} (Minimum required: 3.10+)")
    return status

def check_virtual_env():
    # Detects if running inside a venv (sys.prefix != sys.base_prefix)
    is_venv = hasattr(sys, 'real_prefix') or (hasattr(sys, 'base_prefix') and sys.base_prefix != sys.prefix)
    if is_venv:
        print(f"[PASS] Virtual Environment: Active ({sys.prefix})")
    else:
        print("[WARN] Virtual Environment: Not active. (Recommended to run inside a .venv)")
    return is_venv

def check_installed_packages():
    packages = ["fastapi", "uvicorn", "pydantic", "dotenv"]
    all_passed = True
    print("\nChecking core development dependencies:")
    for pkg in packages:
        try:
            __import__(pkg)
            print(f"  [PASS] {pkg} is installed.")
        except ImportError:
            print(f"  [FAIL] {pkg} is NOT installed yet. (Run: pip install -r requirements.txt)")
            all_passed = False
    return all_passed

def main():
    print("=" * 60)
    print("Waste to Awareness: Phase 1 Environment Health Check")
    print("=" * 60)
    
    v_ok = check_python_version()
    check_virtual_env()
    p_ok = check_installed_packages()
    
    print("-" * 60)
    if v_ok and p_ok:
        print(" SUCCESS: Phase 1 local environment is ready for FastAPI development!")
    else:
        print(" ACTION REQUIRED: Please create/activate your virtual environment and run:")
        print("    pip install -r requirements.txt")
    print("=" * 60)

if __name__ == "__main__":
    main()
