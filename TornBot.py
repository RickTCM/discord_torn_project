import TornAPIWrapper
import discord
from TornAPIWrapper import InvalidKey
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
        print(f"{discord_id}'s cooldown is {drug_cooldown}")
        return drug_cooldown
    except InvalidKey:
        return False

class MyClient(commands.Bot): # command.Bot inherits all commands from discord.Client
    async def setup_hook(self):
        self.cooldown_checker.start() # Start recurring background tasks
        await self.tree.sync(guild=GUILD_ID) # Synchronise slash commands

    @tasks.loop(seconds=15)
    async def cooldown_checker(self):
        print("Checking cooldowns")
        usercount_setup = (supabase.table(SUPABASE_TABLE_NAME).select("*", count="exact").execute()) # finds how many users are currently in the table
        usercount = usercount_setup.count
        user = 0
        while user != usercount: # starts a for loop equal to the amount of users
            user_discord_id = (supabase.table(SUPABASE_TABLE_NAME).select("discord_id").execute()) # will fetch all the discord IDs and put them in a embedded dict in a list
            user_torn_key = (supabase.table(SUPABASE_TABLE_NAME).select("torn_key").execute()) # will fetch all the torn keys and put them in a embedded dict in a list
            user_toggle_state = (supabase.table(SUPABASE_TABLE_NAME).select("notification_toggle").execute()) #ditto for the notification toggle for user
            user_has_been_notified = (supabase.table(SUPABASE_TABLE_NAME).select("has_notified").execute()) # has the user already been notified that their cooldown is expired
            current_cooldown = getusercooldown(user_torn_key.data[user]["torn_key"],user_discord_id.data[user]["discord_id"]) # will loop through every user, and extract the raw data from the embedded dict in a list, getting both the raw discord ID and the raw torn key
            sendable_user_address = await self.fetch_user(user_discord_id.data[user]["discord_id"])  # grabs an ID format for discord user communication the bot understands
            if current_cooldown is False: #if the torn key is broken, notify the user
                await sendable_user_address.send("Your torn key is invalid. Please update it.")
            elif not user_toggle_state.data[user]["notification_toggle"]: # If the user has notification toggle off, skip the check entirely and move onto the next user
                pass
            elif current_cooldown <= 15: # To account for bot / server delay, if cooldown has left than 30 seconds left will attempt to dm user
                if user_has_been_notified.data[user]["has_notified"] == True: # If they have already been notiofied, no need to notify them again
                    pass
                else: # If they haven't been notified and drug cooldown is nearly 0, notify them
                    await sendable_user_address.send("Your drug cooldown has finished!")
                    (supabase.table(SUPABASE_TABLE_NAME).update({"has_notified":True}).eq("torn_key",user_torn_key.data[user]["torn_key"]).execute()) # Once they're notified, their status can be updated so
            elif current_cooldown > 60: # a user's notified status can be updated any other time that the bot isn't trying to notify them
                if user_has_been_notified.data[user]["has_notified"] == False: # If it's already update and primed for next notification no need to do anything
                    pass
                else:
                    (supabase.table(SUPABASE_TABLE_NAME).update({"has_notified":False}).eq("torn_key",user_torn_key.data[user]["torn_key"]).execute()) #If not, set it to False so bot can notify the user when cooldown is 0
            user += 1
            # This whole task came to me in a fucking dream
            # I only half know how the fuck it works
            # discord.py is the most ANNOYING DOGSHIT module i ever have had to work with (so far)
            # very unhelpful, but eventually i figured it out
            # self this, self that, how's about you KILL YOURSELF!!!!!!!!!!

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

my_intents = discord.Intents.default() # Gives a table of bot's "subscriptions to certain types of events and information from Discord." to be that of all but message, server and user perms
my_intents.message_content = True # Sets message permissions to be true within that table

calling_client = MyClient(
    command_prefix="!",
    intents=my_intents
) # Sets the actual bot's permissions to be that of the preset table

@calling_client.tree.command(
    name="register",
    description="Paste a Minimal Access Torn API Key",
    guild=GUILD_ID
)
async def registeruser(interaction: discord.Interaction, minimal_access_key: str): # some black magic bullshit i came up when high
    api_call = getusercooldown(minimal_access_key, interaction.user) # see origin function, will either return false or the value of the cooldown
    if api_call is not False: # When registering the user, make sure the key works by actually calling it
        try: # If call is successful, make sure that the bot can DM the user
            await interaction.response.send_message(
                "Check your direct messages!",
                ephemeral=True
            )
            await interaction.user.send(
                "API Key successfully registered!",
            )
        except discord.Forbidden:
            await interaction.response.send_message( # If not, make sure the user knows this
                "I couldn't DM you! Please check your privacy settings!",
                ephemeral=True
            )
            return
    else:
        await interaction.response.send_message(
            "Invalid API Key! Please make sure it is at least a Minimal Access API Key",
            ephemeral=True
        )
        return #if it doesn't call anything or anything else is invalid, then break / return the function so that no bad can ever happen
    (supabase.table(SUPABASE_TABLE_NAME)
     .upsert({
        "torn_key":minimal_access_key,
        "discord_id":interaction.user.id})
     .execute())

@calling_client.tree.command(
    name="update",
    description="Update your Torn Key",
    guild=GUILD_ID
)
async def updateuser(interaction: discord.Interaction, minimal_access_key: str):
    api_call = getusercooldown(minimal_access_key,interaction.user)
    if api_call is False:
        await interaction.response.send_message(
            "Invalid API Key! Please make sure it is at least a Minimal Access API Key",
            ephemeral=True
        )
        return
    getresponse = (supabase.table(SUPABASE_TABLE_NAME) # sets the command to update the table as a variable
     .update({
        "torn_key": minimal_access_key})
    .eq( # looks for interacting user's discord ID and attempts to update it
        "discord_id",interaction.user.id)
    .select("discord_id") # looks for the discord id of the row just modified if it didnt modify anything (i.e. there is no user by that discord id), returns false
    .execute())
    if not getresponse.data: # sees if there's any response from that
        await interaction.response.send_message(  # If fails to find a matching discord id, asks
            "You are not registered! Please do /register first!",
            ephemeral=True
        )
        return
    await interaction.response.send_message( # only IF there was a discord id, and the key is valid then it responds with this
        "API Key updated!",
        ephemeral=True)

@calling_client.tree.command(
    name="cooldown_toggle",
    description="Toggle whether the bot DMs you when your drug cooldown is down. Default: On",
    guild=GUILD_ID
)
async def notiftoggle(interaction: discord.Interaction):
    getresponse = (supabase.table(SUPABASE_TABLE_NAME) # sets the command to update the table as a variable
     .select(
        "discord_id") # selects just the discord_id column
    .eq(
        "discord_id",interaction.user.id) # in the selected discord id column, searches whether the interacted user's id is present, if it isn't, return false
    .execute())
    if not getresponse.data: # sees if there's any response from that
        await interaction.response.send_message(  # If fails to find a matching discord id, asks
            "You are not registered! Please do /register first!",
            ephemeral=True
        )
        return

    getcurrentnotifstatus = (supabase.table(SUPABASE_TABLE_NAME)
    .select(
        "notification_toggle") # fetches the notification toggle so that user's notification toggle can be searched up
    .eq(
        "discord_id",interaction.user.id) # checks the specific row of the matching user ID
    .execute())
    if getcurrentnotifstatus.data[0]['notification_toggle'] == True: # getcurrentnotifstatus returns a dict in a set, [0] returns just the dic, ['notification_toggle] returns the actual state
        (supabase.table(SUPABASE_TABLE_NAME)
         .update({
            "notification_toggle":"False"}) # Since this is checking if the toggle is set to true, then we just set it to false
         .eq(
            "discord_id", interaction.user.id) # Changes the toggle on the row containing the discord user's id
         .execute())
        await interaction.response.send_message(
            "You will no longer receive cooldown notifications!",
            ephemeral=True
        )
    elif getcurrentnotifstatus.data[0]['notification_toggle'] == False:
        (supabase.table(SUPABASE_TABLE_NAME)
         .update({
            "notification_toggle":"True"}) # da opposite :D
         .eq(
            "discord_id", interaction.user.id)
         .execute())
        await interaction.response.send_message(
            "You will now receive cooldown notifications!",
            ephemeral=True
        )
    else:
        await interaction.response.send_message(
            "Encuontered error! Please try again later!",
            ephemeral=True
        )

@calling_client.tree.command(
    name="unregister",
    description="Remove yourself from the bot completely and no longer receive notifications",
    guild=GUILD_ID
)
async def deluser(interaction: discord.Interaction):
    getresponse = (supabase.table(SUPABASE_TABLE_NAME)  # sets the command to update the table as a variable
                   .select(
        "discord_id")  # selects just the discord_id column
                   .eq(
        "discord_id",
        interaction.user.id)  # in the selected discord id column, searches whether the interacted user's id is present, if it isn't, return false
                   .execute())
    if not getresponse.data:  # sees if there's any response from that
        await interaction.response.send_message(  # If fails to find a matching discord id, asks
            "You are not registered!",
            ephemeral=True
        )
        return

    (supabase.table(SUPABASE_TABLE_NAME)
     .delete()
     .eq("discord_id",interaction.user.id) # Deletes the row with the ID matching the user discord ID
     .execute())
    await interaction.response.send_message(
        "Removed you from the bot! Thank you for trying us, please come again!",
        ephemeral=True
    )

calling_client.run(DISCORD_BOT_TOKEN) #run that hoe