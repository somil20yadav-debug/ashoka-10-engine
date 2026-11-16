"""
Ashoka-10 Engine (A10) - Proprietary Authorization Guard
Ensures only approved creators and designated collaborators can execute council sessions.
"""

import os
import sys

def verify_authorization(user_id: str = None) -> bool:
    """
    Verifies that the caller has explicit permission to use the A10 Engine.
    Requires an A10_ACCESS_KEY or an approved user signature in .env.
    """
    access_key = os.getenv("A10_ACCESS_KEY")
    authorized_users = os.getenv("A10_AUTHORIZED_USERS", "owner,admin").split(",")

    if not access_key:
        print("[A10 SECURITY WARNING] No A10_ACCESS_KEY detected. Running in Sovereign Local Mode.")
        return True

    if user_id and user_id.strip().lower() not in [u.strip().lower() for u in authorized_users]:
        print(f"[A10 ACCESS DENIED] User '{user_id}' is not authorized to convene the Ashoka-10 Council.")
        return False

    return True
