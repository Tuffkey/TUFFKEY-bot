import os
import random
import sqlite3
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
DB_PATH = Path(__file__).resolve().parent.parent / "tuffkey.db"

intents = discord.Intents.default()
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)


def connect():
    return sqlite3.connect(DB_PATH)


def ensure_user(user_id: int):
    with connect() as db:
        db.execute(
            "INSERT OR IGNORE INTO users (user_id, balance, last_daily) VALUES (?, 1000, 0)",
            (user_id,),
        )


def get_balance(user_id: int) -> int:
    ensure_user(user_id)
    with connect() as db:
        row = db.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return row[0]


def change_balance(user_id: int, amount: int):
    ensure_user(user_id)
    with connect() as db:
        db.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))


@bot.event
async def on_ready():
    try:
        synced = await bot.tree.sync()
        print(f"Synced {len(synced)} slash commands.")
    except Exception as exc:
        print(f"Command sync failed: {exc}")
    print(f"TUFFKEY is online as {bot.user}!")


@bot.tree.command(name="help", description="Show TUFFKEY's available commands")
async def help_command(interaction: discord.Interaction):
    embed = discord.Embed(
        title="👑 TUFFKEY Commands",
        description="Your all-in-one Discord companion.",
        color=discord.Color.purple(),
    )
    embed.add_field(name="💰 Economy", value="`/balance` `/daily` `/work` `/pay`", inline=False)
    embed.add_field(name="🎰 Casino", value="`/blackjack`", inline=False)
    embed.add_field(name="🛡️ Moderation", value="Moderation commands are coming next.", inline=False)
    embed.set_footer(text="TUFFKEY • One Bot. Unlimited Power.")
    await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.tree.command(name="balance", description="Check your TUFFKEY coin balance")
async def balance(interaction: discord.Interaction):
    coins = get_balance(interaction.user.id)
    await interaction.response.send_message(f"💰 {interaction.user.mention}, you have **{coins:,}** coins.")


@bot.tree.command(name="daily", description="Claim your daily coins")
async def daily(interaction: discord.Interaction):
    ensure_user(interaction.user.id)
    now = int(__import__("time").time())
    with connect() as db:
        row = db.execute("SELECT last_daily FROM users WHERE user_id = ?", (interaction.user.id,)).fetchone()
        elapsed = now - row[0]
        if elapsed < 86400:
            hours = (86400 - elapsed) // 3600
            minutes = ((86400 - elapsed) % 3600) // 60
            await interaction.response.send_message(
                f"⏳ Your next daily reward is available in **{hours}h {minutes}m**.",
                ephemeral=True,
            )
            return
        reward = 67676767
        db.execute(
            "UPDATE users SET balance = balance + ?, last_daily = ? WHERE user_id = ?",
            (reward, now, interaction.user.id),
        )
    await interaction.response.send_message(f"🎁 You claimed **{reward:,}** daily coins!")


@bot.tree.command(name="work", description="Work to earn some coins")
async def work(interaction: discord.Interaction):
    reward = random.randint(676767, 696969)
    change_balance(interaction.user.id, reward)
    jobs = ["fixed a server bug", "delivered pizza", "built a website", "won a coding contest"]
    await interaction.response.send_message(
        f"🧰 You {random.choice(jobs)} and earned **{reward:,}** coins!"
    )


@bot.tree.command(name="pay", description="Send coins to another member")
@app_commands.describe(member="Who should receive the coins?", amount="Amount to send")
async def pay(interaction: discord.Interaction, member: discord.Member, amount: app_commands.Range[int, 1, 1_000_000]):
    if member.bot or member.id == interaction.user.id:
        await interaction.response.send_message("❌ You can't pay that member.", ephemeral=True)
        return
    if get_balance(interaction.user.id) < amount:
        await interaction.response.send_message("❌ You don't have enough coins.", ephemeral=True)
        return
    change_balance(interaction.user.id, -amount)
    change_balance(member.id, amount)
    await interaction.response.send_message(
        f"💸 {interaction.user.mention} sent **{amount:,}** coins to {member.mention}."
    )


def card():
    return random.choice(["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"])


def hand_value(hand):
    total = 0
    aces = 0
    for c in hand:
        if c == "A":
            total += 11
            aces += 1
        elif c in ("J", "Q", "K"):
            total += 10
        else:
            total += int(c)
    while total > 21 and aces:
        total -= 10
        aces -= 1
    return total


class BlackjackView(discord.ui.View):
    def __init__(self, user_id: int, bet: int):
        super().__init__(timeout=90)
        self.user_id = user_id
        self.bet = bet
        self.player = [card(), card()]
        self.dealer = [card(), card()]
        self.finished = False

    def board(self, reveal=False):
        dealer_cards = self.dealer if reveal else [self.dealer[0], "❔"]
        dealer_text = " ".join(dealer_cards)
        player_text = " ".join(self.player)
        desc = f"**Dealer:** {dealer_text}\n**You:** {player_text} ({hand_value(self.player)})"
        if reveal:
            desc += f"\n**Dealer total:** {hand_value(self.dealer)}"
        return discord.Embed(title="🃏 TUFFKEY Blackjack", description=desc, color=discord.Color.purple())

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("This isn't your game!", ephemeral=True)
            return False
        if self.finished:
            await interaction.response.send_message("This game has ended.", ephemeral=True)
            return False
        return True

    async def finish(self, interaction, outcome):
        self.finished = True
        for child in self.children:
            child.disabled = True
        if outcome == "win":
            change_balance(self.user_id, self.bet * 2)
            result = f"🎉 You won **{self.bet:,}** coins!"
        elif outcome == "push":
            change_balance(self.user_id, self.bet)
            result = "🤝 Push! Your bet was returned."
        else:
            result = f"💀 You lost **{self.bet:,}** coins."
        embed = self.board(reveal=True)
        embed.add_field(name="Result", value=result, inline=False)
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="Hit", style=discord.ButtonStyle.success)
    async def hit(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.player.append(card())
        if hand_value(self.player) > 21:
            await self.finish(interaction, "lose")
        else:
            await interaction.response.edit_message(embed=self.board(), view=self)

    @discord.ui.button(label="Stand", style=discord.ButtonStyle.primary)
    async def stand(self, interaction: discord.Interaction, button: discord.ui.Button):
        while hand_value(self.dealer) < 17:
            self.dealer.append(card())
        p, d = hand_value(self.player), hand_value(self.dealer)
        if d > 21 or p > d:
            result = "win"
        elif p == d:
            result = "push"
        else:
            result = "lose"
        await self.finish(interaction, result)

    @discord.ui.button(label="Double Down", style=discord.ButtonStyle.secondary)
    async def double_down(self, interaction: discord.Interaction, button: discord.ui.Button):
        if len(self.player) != 2:
            await interaction.response.send_message("Double Down is only available on your first move.", ephemeral=True)
            return
        if get_balance(self.user_id) < self.bet:
            await interaction.response.send_message("You don't have enough coins to double down.", ephemeral=True)
            return
        change_balance(self.user_id, -self.bet)
        self.bet *= 2
        self.player.append(card())
        if hand_value(self.player) > 21:
            await self.finish(interaction, "lose")
            return
        while hand_value(self.dealer) < 17:
            self.dealer.append(card())
        p, d = hand_value(self.player), hand_value(self.dealer)
        result = "win" if d > 21 or p > d else ("push" if p == d else "lose")
        await self.finish(interaction, result)


@bot.tree.command(name="blackjack", description="Play blackjack with TUFFKEY coins")
@app_commands.describe(bet="How many coins to bet")
async def blackjack(interaction: discord.Interaction, bet: app_commands.Range[int, 10, 1_000_000]):
    if get_balance(interaction.user.id) < bet:
        await interaction.response.send_message("❌ You don't have enough coins for that bet.", ephemeral=True)
        return
    change_balance(interaction.user.id, -bet)
    view = BlackjackView(interaction.user.id, bet)
    await interaction.response.send_message(embed=view.board(), view=view)


def init_db():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                balance INTEGER NOT NULL DEFAULT 1000,
                last_daily INTEGER NOT NULL DEFAULT 0
            )
        """)


if __name__ == "__main__":
    if not TOKEN:
        raise RuntimeError("Missing DISCORD_TOKEN. Copy .env.example to .env and add your bot token.")
    init_db()
    bot.run(TOKEN)
