import os
import random
import sqlite3
import time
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
        row = db.execute(
            "SELECT balance FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
        return int(row[0])


def change_balance(user_id: int, amount: int):
    ensure_user(user_id)
    with connect() as db:
        db.execute(
            "UPDATE users SET balance = balance + ? WHERE user_id = ?",
            (amount, user_id),
        )


def take_bet(user_id: int, amount: int) -> bool:
    """Atomically deduct a bet only if the user has enough coins."""
    ensure_user(user_id)
    with connect() as db:
        cur = db.execute(
            "UPDATE users SET balance = balance - ? WHERE user_id = ? AND balance >= ?",
            (amount, user_id, amount),
        )
        return cur.rowcount == 1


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
    embed.add_field(
        name="💰 Economy",
        value="`/balance` `/daily` `/work` `/pay` `/leaderboard`",
        inline=False,
    )
    embed.add_field(
        name="🎰 Casino",
        value="`/blackjack` `/coinflip` `/slots` `/mines`",
        inline=False,
    )
    embed.set_footer(text="TUFFKEY • One Bot. Unlimited Power.")
    await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.tree.command(name="balance", description="Check your TUFFKEY coin balance")
async def balance(interaction: discord.Interaction):
    coins = get_balance(interaction.user.id)
    await interaction.response.send_message(
        f"💰 {interaction.user.mention}, you have **{coins:,}** coins."
    )


@bot.tree.command(name="daily", description="Claim your daily coins")
async def daily(interaction: discord.Interaction):
    ensure_user(interaction.user.id)
    now = int(time.time())
    with connect() as db:
        row = db.execute(
            "SELECT last_daily FROM users WHERE user_id = ?",
            (interaction.user.id,),
        ).fetchone()
        elapsed = now - row[0]
        if elapsed < 86400:
            remaining = 86400 - elapsed
            hours = remaining // 3600
            minutes = (remaining % 3600) // 60
            await interaction.response.send_message(
                f"⏳ Your next daily reward is available in **{hours}h {minutes}m**.",
                ephemeral=True,
            )
            return
        reward = 5000
        db.execute(
            "UPDATE users SET balance = balance + ?, last_daily = ? WHERE user_id = ?",
            (reward, now, interaction.user.id),
        )
    await interaction.response.send_message(
        f"🎁 You claimed **{reward:,}** daily coins!"
    )


@bot.tree.command(name="work", description="Work to earn some coins")
async def work(interaction: discord.Interaction):
    reward = random.randint(1000, 3000)
    change_balance(interaction.user.id, reward)
    jobs = [
        "fixed a server bug",
        "delivered pizza",
        "built a website",
        "won a coding contest",
        "designed a cool logo",
    ]
    await interaction.response.send_message(
        f"🧰 You {random.choice(jobs)} and earned **{reward:,}** coins!"
    )


@bot.tree.command(name="pay", description="Send coins to another member")
@app_commands.describe(member="Who should receive the coins?", amount="Amount to send")
async def pay(
    interaction: discord.Interaction,
    member: discord.Member,
    amount: app_commands.Range[int, 1, 1_000_000],
):
    if member.bot or member.id == interaction.user.id:
        await interaction.response.send_message(
            "❌ You can't pay that member.", ephemeral=True
        )
        return
    if not take_bet(interaction.user.id, amount):
        await interaction.response.send_message(
            "❌ You don't have enough coins.", ephemeral=True
        )
        return
    change_balance(member.id, amount)
    await interaction.response.send_message(
        f"💸 {interaction.user.mention} sent **{amount:,}** coins to {member.mention}."
    )


@bot.tree.command(name="leaderboard", description="Show the richest TUFFKEY users")
async def leaderboard(interaction: discord.Interaction):
    with connect() as db:
        rows = db.execute(
            "SELECT user_id, balance FROM users ORDER BY balance DESC LIMIT 10"
        ).fetchall()
    if not rows:
        await interaction.response.send_message(
            "No balances yet. Use `/daily` to get started!"
        )
        return

    lines = []
    for rank, (user_id, coins) in enumerate(rows, start=1):
        member = interaction.guild.get_member(user_id) if interaction.guild else None
        name = member.display_name if member else f"User {user_id}"
        medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(rank, f"`#{rank}`")
        lines.append(f"{medal} **{name}** — {coins:,} coins")

    embed = discord.Embed(
        title="🏆 TUFFKEY Coin Leaderboard",
        description="\n".join(lines),
        color=discord.Color.gold(),
    )
    await interaction.response.send_message(embed=embed)


# -------------------- BLACKJACK --------------------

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
        desc = (
            f"**Dealer:** {' '.join(dealer_cards)}\n"
            f"**You:** {' '.join(self.player)} ({hand_value(self.player)})"
        )
        if reveal:
            desc += f"\n**Dealer total:** {hand_value(self.dealer)}"
        return discord.Embed(
            title="🃏 TUFFKEY Blackjack",
            description=desc,
            color=discord.Color.purple(),
        )

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "This isn't your game!", ephemeral=True
            )
            return False
        if self.finished:
            await interaction.response.send_message(
                "This game has ended.", ephemeral=True
            )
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
        result = "win" if d > 21 or p > d else ("push" if p == d else "lose")
        await self.finish(interaction, result)

    @discord.ui.button(label="Double Down", style=discord.ButtonStyle.secondary)
    async def double_down(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        if len(self.player) != 2:
            await interaction.response.send_message(
                "Double Down is only available on your first move.",
                ephemeral=True,
            )
            return
        if not take_bet(self.user_id, self.bet):
            await interaction.response.send_message(
                "You don't have enough coins to double down.", ephemeral=True
            )
            return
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
async def blackjack(
    interaction: discord.Interaction,
    bet: app_commands.Range[int, 10, 1_000_000],
):
    if not take_bet(interaction.user.id, bet):
        await interaction.response.send_message(
            "❌ You don't have enough coins for that bet.", ephemeral=True
        )
        return
    view = BlackjackView(interaction.user.id, bet)
    await interaction.response.send_message(embed=view.board(), view=view)


# -------------------- COINFLIP --------------------

@bot.tree.command(name="coinflip", description="Bet coins on heads or tails")
@app_commands.describe(bet="How many coins to bet", choice="Choose heads or tails")
@app_commands.choices(
    choice=[
        app_commands.Choice(name="Heads", value="heads"),
        app_commands.Choice(name="Tails", value="tails"),
    ]
)
async def coinflip(
    interaction: discord.Interaction,
    bet: app_commands.Range[int, 10, 1_000_000],
    choice: app_commands.Choice[str],
):
    if not take_bet(interaction.user.id, bet):
        await interaction.response.send_message(
            "❌ You don't have enough coins.", ephemeral=True
        )
        return
    result = random.choice(["heads", "tails"])
    if result == choice.value:
        winnings = bet * 2
        change_balance(interaction.user.id, winnings)
        message = f"🎉 It's **{result.title()}**! You won **{bet:,}** coins."
    else:
        message = f"💀 It's **{result.title()}**! You lost **{bet:,}** coins."
    await interaction.response.send_message(message)


# -------------------- SLOTS --------------------

@bot.tree.command(name="slots", description="Spin the TUFFKEY slot machine")
@app_commands.describe(bet="How many coins to bet")
async def slots(
    interaction: discord.Interaction,
    bet: app_commands.Range[int, 10, 1_000_000],
):
    if not take_bet(interaction.user.id, bet):
        await interaction.response.send_message(
            "❌ You don't have enough coins.", ephemeral=True
        )
        return

    symbols = ["🍒", "🍋", "🍇", "🔔", "💎", "7️⃣"]
    reels = [random.choice(symbols) for _ in range(3)]
    if reels[0] == reels[1] == reels[2]:
        multiplier = 10 if reels[0] == "7️⃣" else 5
        payout = bet * multiplier
        change_balance(interaction.user.id, payout)
        result = f"🎉 JACKPOT! **{multiplier}x** payout: **{payout:,}** coins!"
    elif len(set(reels)) == 2:
        payout = bet * 2
        change_balance(interaction.user.id, payout)
        result = f"✨ Two matching symbols! You won **{bet:,}** coins."
    else:
        result = f"💀 No match. You lost **{bet:,}** coins."

    await interaction.response.send_message(
        f"🎰 **[ {' | '.join(reels)} ]**\n{result}"
    )


# -------------------- MINES --------------------

class MinesView(discord.ui.View):
    def __init__(self, user_id: int, bet: int):
        super().__init__(timeout=120)
        self.user_id = user_id
        self.bet = bet
        self.mines = set(random.sample(range(24), 3))
        self.safe_picks = set()
        self.finished = False
        self.multiplier = 1.0
        self.status = "Pick a tile. There are 3 hidden mines."
        self.tiles = []
        for index in range(24):
            button = discord.ui.Button(
                label="❔",
                style=discord.ButtonStyle.secondary,
                row=index // 5,
            )
            button.callback = self.make_callback(index)
            self.tiles.append(button)
            self.add_item(button)
        self.cashout_button = discord.ui.Button(
            label="Cash out", style=discord.ButtonStyle.success, row=4
        )
        self.cashout_button.callback = self.cashout
        # Use 24 tiles plus the cash-out button: Discord allows at most 25 components.
        self.cashout_button.row = 4
        self.add_item(self.cashout_button)

    def make_callback(self, index):
        async def callback(interaction: discord.Interaction):
            if interaction.user.id != self.user_id:
                await interaction.response.send_message(
                    "This isn't your mines game!", ephemeral=True
                )
                return
            if self.finished:
                await interaction.response.send_message(
                    "This game has ended.", ephemeral=True
                )
                return
            if index in self.safe_picks:
                await interaction.response.send_message(
                    "You already picked that tile.", ephemeral=True
                )
                return
            button = self.tiles[index]
            if index in self.mines:
                button.label = "💣"
                button.style = discord.ButtonStyle.danger
                self.finished = True
                self.reveal_all()
                self.status = f"💥 Boom! You lost **{self.bet:,}** coins."
                await interaction.response.edit_message(
                    content=self.message_text(), view=self
                )
                return

            self.safe_picks.add(index)
            button.label = "💎"
            button.style = discord.ButtonStyle.success
            self.multiplier *= 1.18
            potential = int(self.bet * self.multiplier)
            self.status = (
                f"💎 Safe! **{len(self.safe_picks)}** safe picks. "
                f"Cash-out value: **{potential:,}** coins."
            )
            await interaction.response.edit_message(
                content=self.message_text(), view=self
            )

        return callback

    def message_text(self):
        return (
            f"💣 **TUFFKEY Mines** — Bet: **{self.bet:,}** coins\n"
            f"{self.status}\n"
            f"Multiplier: **{self.multiplier:.2f}x**"
        )

    def reveal_all(self):
        for index, button in enumerate(self.tiles):
            if index in self.mines and index not in self.safe_picks:
                button.label = "💣"
                button.style = discord.ButtonStyle.danger
            elif index in self.safe_picks:
                button.label = "💎"
                button.style = discord.ButtonStyle.success
            button.disabled = True
        self.cashout_button.disabled = True

    async def cashout(self, interaction: discord.Interaction):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "This isn't your mines game!", ephemeral=True
            )
            return
        if self.finished:
            await interaction.response.send_message(
                "This game has ended.", ephemeral=True
            )
            return
        if not self.safe_picks:
            await interaction.response.send_message(
                "Pick at least one safe tile before cashing out.",
                ephemeral=True,
            )
            return
        self.finished = True
        payout = int(self.bet * self.multiplier)
        change_balance(self.user_id, payout)
        self.status = f"💰 Cashed out **{payout:,}** coins!"
        self.reveal_all()
        await interaction.response.edit_message(
            content=self.message_text(), view=self
        )

    async def on_timeout(self):
        if not self.finished:
            self.finished = True
            self.reveal_all()


@bot.tree.command(name="mines", description="Play Mines and cash out before hitting a mine")
@app_commands.describe(bet="How many coins to bet")
async def mines(
    interaction: discord.Interaction,
    bet: app_commands.Range[int, 10, 1_000_000],
):
    if not take_bet(interaction.user.id, bet):
        await interaction.response.send_message(
            "❌ You don't have enough coins.", ephemeral=True
        )
        return
    view = MinesView(interaction.user.id, bet)
    await interaction.response.send_message(
        content=view.message_text(), view=view
    )


def init_db():
    with connect() as db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                balance INTEGER NOT NULL DEFAULT 1000,
                last_daily INTEGER NOT NULL DEFAULT 0
            )
            """
        )


if __name__ == "__main__":
    if not TOKEN:
        raise RuntimeError("Missing DISCORD_TOKEN. Add it in your hosting environment variables.")
    init_db()
    bot.run(TOKEN)
