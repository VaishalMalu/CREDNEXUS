"""Centralized database client & connection exports."""

from database.supabase import SupabaseRestClient, build_supabase_client

__all__ = [
    "SupabaseRestClient",
    "build_supabase_client",
]
