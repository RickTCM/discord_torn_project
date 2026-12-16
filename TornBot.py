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
TEST_SERVER_ID = os.getenv("TEST_SERVER_ID") #gets the raw number for the server ID - needs to be phased out eventually
GUILD_ID = discord.Object(id=TEST_SERVER_ID) #sets the ID to a data type readable by commands
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
SUPABASE_TABLE_NAME = os.getenv("SUPABASE_TABLE_NAME")
supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
#---#

def getusercooldown(torn_api_key, discord_id):  # asks for user torn API key (needs only to view cooldowns)
    try:
        torn = TornAPIWrapper.TornAPIWrapper(api_key=torn_api_key)
        cooldown = torn.user.get_cooldowns()  # actually tests if the key can call at all / can call cooldowns
        drug_cooldown = cooldown['cooldowns']['drug']
        print(f"{discord_id}'s cooldown is {drug_cooldown}")
        return drug_cooldown
    except InvalidKey:
        return False


def getuserbars(torn_api_key, discord_id):
    try:
        torn = TornAPIWrapper.TornAPIWrapper(api_key=torn_api_key)
        bars = torn.user.get_bars()['bars']
        energy_percentage = int((bars['energy']['current'] / bars['energy']['maximum']) * 100)
        nerve_percentage = int((bars['nerve']['current'] / bars['nerve']['maximum']) * 100)
        print(f"{discord_id}'s current energy percentage is {energy_percentage}")
        print(f"{discord_id}'s current nerve percentage is {nerve_percentage}")
    except InvalidKey:
        return False
    return energy_percentage, nerve_percentage

def getusertravel(torn_api_key, discord_id):
    try:
        torn = TornAPIWrapper.TornAPIWrapper(api_key=torn_api_key)
        travel = torn.user.get_travel()['travel']
        if travel['time_left'] > 0:
            print(f"{discord_id} is heading to {travel['destination']}! They will arrive in {travel['time_left']}")
        else:
            print(f"{discord_id} is currently at {travel['destination']}!")
        return travel
    except InvalidKey:
        return False

class MyClient(commands.Bot): # command.Bot inherits all commands from discord.Client
    async def setup_hook(self):
        self.cooldown_checker.start() # Start recurring background tasks
        self.bar_checker.start()
        self.travel_checker.start()
        await self.tree.sync(guild=GUILD_ID) # Synchronise slash commands

    # @tasks.loop(seconds=15): potentially in the future, rather than each function calling the table each time
    # async def table_check(self): have one looping function that calls the table that the other functions can use

    @tasks.loop(seconds=20)
    async def cooldown_checker(self):
        print("Checking cooldowns")
        user_data = (supabase.table(SUPABASE_TABLE_NAME).select("*", count="exact").execute()) # prints out the entire table PLUS the number of users
        usercount = user_data.count
        user = 0
        while user != usercount:
            user_discord_id = user_data.data[user]['discord_id']
            user_torn_key = user_data.data[user]['torn_key']
            user_toggle_state = user_data.data[user]['drug_notification_toggle']
            user_has_been_drug_notified = user_data.data[user]['drug_notified']
            current_cooldown = getusercooldown(user_torn_key,user_discord_id) # will grab the drug cooldown for current user in loop
            sendable_user_address = await self.fetch_user(user_discord_id)  # grabs a sendable user form the bot understands
            if current_cooldown is False: #if the torn key is broken, notify the user
                await sendable_user_address.send("Your torn key is invalid. Please update it.")
            elif user_toggle_state is False: # If the user has notification toggle off, skip the check entirely and move onto the next user
                pass
            elif current_cooldown <= 15: # To account for bot / server delay, if cooldown has left than 15 seconds left will attempt to dm user
                if user_has_been_drug_notified is True: # If they have already been notified, no need to notify them again
                    pass
                else: # If they haven't been notified and drug cooldown is nearly 0, notify them
                    await sendable_user_address.send("Your drug cooldown has finished!")
                    (supabase.table(SUPABASE_TABLE_NAME).update({"drug_notified":True}).eq("torn_key",user_torn_key).execute()) # Once they're notified, their status can be updated so
            else: # a user's notified status can be updated any other time that the bot isn't trying to notify them
                if user_has_been_drug_notified is False: # If it's already updated and primed for next notification no need to do anything
                    pass
                else: #If not, set it to False so bot can notify the user when cooldown is 0
                    (supabase.table(SUPABASE_TABLE_NAME).update({"drug_notified":False}).eq("torn_key",user_torn_key).execute())
            user += 1

    @tasks.loop(seconds=20)
    async def bar_checker(self):
        print("Checking bars")
        user_data = (supabase.table(SUPABASE_TABLE_NAME).select("*",count="exact").execute())  # prints out the entire table PLUS the number of users
        usercount = user_data.count
        user = 0
        while user != usercount:
            #user_data.data gets only the values from each cell within the table,
            # [user] selects the corresponding number role,
            # [name] fetches the value within the named column of that row
            user_discord_id = user_data.data[user]['discord_id']
            user_torn_key = user_data.data[user]['torn_key']
            user_nerve_toggle_state = user_data.data[user]['nerve_notification_toggle']
            user_energy_toggle_state = user_data.data[user]['energy_notification_toggle']
            user_has_been_energy_notified = user_data.data[user]['energy_notified']
            user_has_been_nerve_notified = user_data.data[user]['nerve_notified']
            current_bars = getuserbars(user_torn_key,user_discord_id)  # will grab the bars for current user in loop, 0 is energy percentage, 1 is nerve percentage
            sendable_user_address = await self.fetch_user(user_discord_id)  # grabs a sendable user form the bot understands
            if current_bars is False:  # if the torn key is broken, notify the user
                await sendable_user_address.send("Your torn key is invalid, please update it.")
                return
            toggle_count = 0  # toggle_count[0] is checking energy bars, toggle_count[1] is checking nerve bars
            for toggle in [[user_energy_toggle_state,user_has_been_energy_notified, "energy", 'energy_notified'],[user_nerve_toggle_state,user_has_been_nerve_notified, "nerve", "nerve_notified"]]:
                # Toggle[0] is the energy/nerve's notification toggle, whether it's set to OFF or ON
                # Toggle[1] is whether the user has already been notified
                # Toggle[2] is the actual string 'energy/nerve' for use in notifying user
                # Toggle[3] is the string for toggle[1] within the actual supabase table, used to mark that user has been notified
                if toggle[0] is True: # If respectively bar toggle is off, skip entirely
                    print (f"{toggle[2]} {current_bars[toggle_count]}")
                    if current_bars[toggle_count] >= 99: # Due to silly data behaviour, need to detect if bar is above 99% (which will be 100% in most cases)
                        print(f"{sendable_user_address}'s {toggle[2]} bar is at 100!")
                        if toggle[1] is False:
                            print(f"Notifying {sendable_user_address} about their {toggle[2]} bar")
                            await sendable_user_address.send(
                                f"Your {toggle[2]} bar is full!"
                            )
                            print("Changing their notified state to true!")
                            (supabase.table(SUPABASE_TABLE_NAME).update({toggle[3]:True}).eq("torn_key",user_torn_key).execute())
                    elif toggle[1] is True:
                        print(f"{sendable_user_address} has not been notified. Changing their notified status to false.")
                        (supabase.table(SUPABASE_TABLE_NAME).update({toggle[3]:False}).eq("torn_key",user_torn_key).execute())
                toggle_count += 1
            user += 1 # loops through every user

    @tasks.loop(seconds=20)
    async def travel_checker(self):
        print("Checking travel")
        user_data = (supabase.table(SUPABASE_TABLE_NAME).select(
            "*",
            count="exact"
        ).execute())  # prints out the entire table PLUS the number of users
        usercount = user_data.count
        user = 0
        while user != usercount:
            user_discord_id = user_data.data[user]['discord_id']
            user_torn_key = user_data.data[user]['torn_key']
            user_travel_toggle_state = user_data.data[user]['travel_notification_toggle']
            user_is_flying = user_data.data[user]['is_flying']
            travel_status = getusertravel(user_torn_key,user_discord_id)
            sendable_user_address = await self.fetch_user(user_discord_id)  # grabs a sendable user form the bot understands
            if user_travel_toggle_state is False:
                pass
            elif travel_status['time_left'] == 0:
                if user_is_flying:
                    await sendable_user_address.send(
                        f"You have landed at {travel_status['destination']}! \n *This is a new feature, you can toggle it by using the /cooldown_toggle command in the server!*"
                    )
                    (supabase.table(SUPABASE_TABLE_NAME).update({"is_flying":False}).eq("torn_key",user_torn_key).execute())
            elif travel_status['time_left'] > 0:
                if user_is_flying is False:
                    (supabase.table(SUPABASE_TABLE_NAME).update({"is_flying":True}).eq("torn_key",user_torn_key).execute())
            user += 1

    @cooldown_checker.before_loop # waits until the bot is properly up
    async def before_cooldown_checker(self):
        await self.wait_until_ready()

    @bar_checker.before_loop
    async def before_bars_checker(self):
        await self.wait_until_ready()

    @travel_checker.before_loop
    async def before_travel_checker(self):
        await self.wait_until_ready()

    async def on_ready(self):
        print(f'Logged in as {self.user}')
        try:
            synced = await self.tree.sync(guild=GUILD_ID) #some bullshit syncing the bot slash commands to discord
            print(f'Synced {len(synced)} commands to guild {GUILD_ID}') #some extra bullshit checking it
        except Exception as e:
            print(f'Error syncing commands: {e}') # checks if the bullshit works


my_intents = discord.Intents.default()  # Gives a table of bot's "subscriptions to certain types of events and information from Discord." to be that of all but message, server and user perms
my_intents.message_content = True  # Sets message permissions to be true within that table

calling_client = MyClient(
    command_prefix="ilovearia",
    intents=my_intents
)  # Sets the actual bot's permissions to be that of the preset table

@calling_client.tree.command(
    name="register",
    description="Paste a Minimal Access Torn API Key",
    guild=GUILD_ID
)
async def registeruser(interaction: discord.Interaction,minimal_access_key: str):  # some black magic bullshit i came up when high
    api_call = getusercooldown(minimal_access_key,interaction.user)  # see origin function, will either return false or the value of the cooldown
    if api_call is not False:  # When registering the user, make sure the key works by actually calling it
        try:  # If call is successful, make sure that the bot can DM the user
            await interaction.response.send_message(
                "Check your direct messages!",
                ephemeral=True
            )
            await interaction.user.send(
                "API Key successfully registered!",
            )
        except discord.Forbidden:
            await interaction.response.send_message(  # If not, make sure the user knows this
                "I couldn't DM you! Please check your privacy settings!",
                ephemeral=True
            )
            return
    else:
        await interaction.response.send_message(
            "Invalid API Key! Please make sure it is at least a Minimal Access API Key",
            ephemeral=True
        )
        return  # if it doesn't call anything or anything else is invalid, then break / return the function so that no bad can ever happen
    (supabase.table(SUPABASE_TABLE_NAME)
     .upsert({
        "torn_key": minimal_access_key,
        "discord_id": interaction.user.id})
     .execute())

@calling_client.tree.command(
    name="update",
    description="Update your Torn Key",
    guild=GUILD_ID
)
async def updateuser(interaction: discord.Interaction, minimal_access_key: str):
    api_call = getusercooldown(minimal_access_key, interaction.user)
    if api_call is False:
        await interaction.response.send_message(
            "Invalid API Key! Please make sure it is at least a Minimal Access API Key",
            ephemeral=True
        )
        return
    getresponse = (supabase.table(SUPABASE_TABLE_NAME)  # sets the command to update the table as a variable
                   .update({
        "torn_key": minimal_access_key})
                   .eq(  # looks for interacting user's discord ID and attempts to update it
        "discord_id", interaction.user.id)
                   .select(
        "discord_id")  # looks for the discord id of the row just modified if it didnt modify anything (i.e. there is no user by that discord id), returns false
                   .execute())
    if not getresponse.data:  # sees if there's any response from that
        await interaction.response.send_message(  # If fails to find a matching discord id, asks
            "You are not registered! Please do /register first!",
            ephemeral=True
        )
        return
    await interaction.response.send_message(
        # only IF there was a discord id, and the key is valid then it responds with this
        "API Key updated!",
        ephemeral=True)


@calling_client.tree.command(
    name="cooldown_toggle",
    description="Toggle options: drug | energy | nerve | travel | all off | all on. Default: All On",
    guild=GUILD_ID
)
async def notiftoggle(interaction: discord.Interaction,which_to_toggle: str):
    user_value = (supabase.table(SUPABASE_TABLE_NAME) # sets the command to update the table as a variable
     .select(
        "*")
    .eq(
        "discord_id",interaction.user.id) # in the selected discord id column, searches whether the interacted user's id is present, if it isn't, return false
    .execute()).data[0]
    if not user_value: # sees if there's any response from that
        await interaction.response.send_message(  # If fails to find a matching discord id, asks
            "You are not registered! Please do /register first!",
            ephemeral=True
        )
        return
    # looks at the user submitted string (which_to_toggle) and tries to match it to the closest related notiication toggle using technical_name_of_toggle
    if which_to_toggle.casefold() == 'drug':
        technical_name_of_toggle = 'drug_notification_toggle'
    elif which_to_toggle.casefold() == 'energy':
        technical_name_of_toggle = 'energy_notification_toggle'
    elif which_to_toggle.casefold() == 'nerve':
        technical_name_of_toggle = 'nerve_notification_toggle'
    elif which_to_toggle.casefold() == 'travel':
        technical_name_of_toggle = 'travel_notification_toggle'
    elif which_to_toggle.casefold() == 'all on':
        technical_name_of_toggle = 'allon'
    elif which_to_toggle.casefold() == 'all off':
        technical_name_of_toggle = 'alloff'
    else:
        await interaction.response.send_message(
            "Invalid option! Please choose from: drug, energy, nerve, all on or all off. Try again please!",
            ephemeral=True
        )
        return

    all_toggle_lists = [
        'drug_notification_toggle',
        'energy_notification_toggle',
        'nerve_notification_toggle',
        'travel_notification_toggle'
    ]

    if technical_name_of_toggle == 'allon':
        for toggle in all_toggle_lists:
            (supabase.table(SUPABASE_TABLE_NAME)
              .update({
                toggle:"True"})
              .eq(
                "discord_id", interaction.user.id)
              .execute())
        await interaction.response.send_message(
            "Toggled all notifications on!",
            ephemeral=True
        )
        return
    elif technical_name_of_toggle == 'alloff':
        for toggle in all_toggle_lists:
            (supabase.table(SUPABASE_TABLE_NAME)
             .update({
                toggle: "False"})
             .eq(
                "discord_id", interaction.user.id)
             .execute())
        await interaction.response.send_message(
            "Toggled all notifications off!",
            ephemeral=True
        )
        return

    getcurrentnotifstatus = user_value[technical_name_of_toggle]

    if getcurrentnotifstatus == True: # getcurrentnotifstatus returns a dict in a set, [0] returns just the dic, [technical_name] returns the actual state
        (supabase.table(SUPABASE_TABLE_NAME)
         .update({
            technical_name_of_toggle:"False"}) # Since this is checking if the toggle is set to true, then we just set it to false
         .eq(
            "discord_id", interaction.user.id) # Changes the toggle on the row containing the discord user's id
         .execute())
        await interaction.response.send_message(
            f"You will no longer receive {which_to_toggle} notifications!",
            ephemeral=True
        )
    else:
        (supabase.table(SUPABASE_TABLE_NAME)
         .update({
            technical_name_of_toggle:"True"}) # da opposite :D
         .eq(
            "discord_id", interaction.user.id)
         .execute())
        await interaction.response.send_message(
            f"You will now receive {which_to_toggle} notifications!",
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
     .eq("discord_id", interaction.user.id)  # Deletes the row with the ID matching the user discord ID
     .execute())
    await interaction.response.send_message(
        "Removed you from the bot! Thank you for trying us, please come again!",
        ephemeral=True
    )

calling_client.run(DISCORD_BOT_TOKEN) #run that hoe