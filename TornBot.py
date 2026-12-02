import discord
import TornAPIWrapper
import supabase
from supabase import create_client
import os

from dotenv import load_dotenv

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
supabase = create_client(SUPABASE_URL, SUPABASE_KEY)


supabase.table("torn_api_keys").upsert({"Torn API Key":"IloveAria", "Discord_ID":6967}).execute()

