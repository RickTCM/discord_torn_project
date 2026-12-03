import TornAPIWrapper
import discord
from discord.ext import commands, tasks
#---#
import os
import supabase
from supabase import create_client
from dotenv import load_dotenv
load_dotenv()
DISCORD_BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN")
TEST_SERVER_ID = os.getenv("TEST_SERVER_ID")
GUILD_ID = discord.Object(id=TEST_SERVER_ID)
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
SUPABASE_TABLE_NAME = os.getenv("SUPABASE_TABLE_NAME")
supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
#---#

def getusercooldown(torn_api_key, discord_id): #asks for user torn API key (needs only to view cooldowns)
    try:
        torn = TornAPIWrapper.TornAPIWrapper(api_key=torn_api_key)
        cooldown = torn.user.get_cooldowns() #actually tests if the key can call at all / can call cooldowns
        drug_cooldown = cooldown['cooldowns']['drug']
        return drug_cooldown
    except Exception as e:
        return False


class MyClient(commands.Bot): # command.Bot inherits all commands from discord.Client
    async def setup_hook(self):
        self.cooldown_checker.start() # Start recurring background tasks
        await self.tree.sync(guild=GUILD_ID) # Synchronise slash commands

    @tasks.loop(seconds=10)
    async def cooldown_checker(self):
        print("Checking cooldowns!")

    @cooldown_checker.before_loop
    async def before_cooldown_checker(self):
        await self.wait_until_ready()

    async def on_ready(self):
        print(f'Logged in as {self.user}')
        try:
            synced = await self.tree.sync(guild=GUILD_ID) #some bullshit syncing the bot slash commands to discord
            print(f'Synced {len(synced)} commands to guild {GUILD_ID}') #some extra bullshit checking it
        except Exception as e:
            print(f'Error syncing commands: {e}') # checks if the bullshit works

    async def on_message(self, message):
        if message.author == self.user:
            return

        if message.content.startswith('hello'):
            await message.channel.send(f'hello there {message.author}')

my_intents = discord.Intents.default() # Gives a table of bot's "subscriptions to certain types of events and information from Discord." to be that of all but message, server and user perms
my_intents.message_content = True # Sets message permissions to be true within that table

calling_client = MyClient(
    command_prefix="!",
    intents=my_intents
) # Sets the actual bot's permissions to be that of the preset table

@calling_client.tree.command(
    name="hello",
    description="Will say hello",
    guild=GUILD_ID
) #creates a slash command
async def sayhello(interaction: discord.Interaction): # some triple T bullshit
    await interaction.response.send_message(
        "Hi there!"
    ) # spit out some nonsense

@calling_client.tree.command(
    name="printer",
    description="Prints out whatever you say!",
    guild=GUILD_ID
)
async def printuserinput(interaction: discord.Interaction, printer: str): # multiple parameters = multiple inputs when doing slash command
    await interaction.response.send_message(
        printer,
        ephemeral=True # only user who did the slash command can see thsi
    )

@calling_client.tree.command(
    name="direct_message",
    description="The bot will personally DM you",
    guild=GUILD_ID
)
async def messageuser(interaction: discord.Interaction):
    try:
        await interaction.user.send( #Grabs the user that ran the slash command and attempts to DM them
            "Hello!"
        )
    except discord.Forbidden: #if discord can't DM them then its probably their privacy settings
        await interaction.response.send_message(
            "I couldn't DM you! Please check your privacy settings!",
            ephemeral=True
        )
        return
    await interaction.response.send_message(
        "DM Sent!",
        ephemeral=True
    )

@calling_client.tree.command(
    name="print_in_dms",
    description="Prints out whatever you say input into your DMS",
    guild=GUILD_ID
)
async def directprint(interaction: discord.Interaction, printer: str):
    try:
        await interaction.user.send(
            printer
        )
    except discord.Forbidden:
        await interaction.response.send_message(
            "I couldn't DM you! Please check your privacy settings!",
            ephemeral=True
        )
        return
    await interaction.response.send_message(
        "User input sent to your DMs!",
        ephemeral=True
    )

@calling_client.tree.command(
    name="register",
    description="Paste a Minimal Access Torn API Key",
    guild=GUILD_ID
)
async def registeruser(interaction: discord.Interaction, minimal_access_key: str): # some black magic bullshit i came up when high
    api_call = getusercooldown(minimal_access_key, interaction.user) # see origin function, will either return false or the value of the cooldown
    if api_call != False: # When registering the user, make sure the key works by actually calling it
        await interaction.response.send_message(
            "API Key successfully registered!",
        )
    else:
        await interaction.response.send_message(
            "Invalid API Key! Please make sure it is at least a Minimal Access API Key",
        )
        return #if it doesn't call anything or anything else is invalid, then break / return the function so that no bad can ever happen
    supabase.table(SUPABASE_TABLE_NAME).upsert({
        "torn_key":minimal_access_key,
        "discord_id":interaction.user.id
    }).execute()

calling_client.run(DISCORD_BOT_TOKEN) #run that hoe