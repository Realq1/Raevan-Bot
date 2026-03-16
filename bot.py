import discord
from discord.ext import commands
from discord import app_commands
import sqlite3
import asyncio

# ═══════════════════════════════════════════════════════
#  AYARLAR
# ═══════════════════════════════════════════════════════
TOKEN = "MTQ4MzA1OTYyNTM5Mjg2NTMxMA.Gt0WIG.RdyID1Aic49Nq_4GOLQPVZmvXfA00r61BH9SyQ"
DB_PATH = "duyuru.db"

VARSAYILAN = {
    "rol_admin":    0,
    "rol_mod":      0,
    "rol_savas":    0,
    "rol_toplanti": 0,
    "rol_acil":     0,
}

# ── Veritabanı ────────────────────────────────────────────
def db():
    return sqlite3.connect(DB_PATH)

def db_olustur():
    con = db()
    con.execute("""
        CREATE TABLE IF NOT EXISTS config (
            anahtar TEXT PRIMARY KEY,
            deger   INTEGER NOT NULL
        )
    """)
    for k, v in VARSAYILAN.items():
        con.execute("INSERT OR IGNORE INTO config (anahtar, deger) VALUES (?, ?)", (k, v))
    con.commit()
    con.close()

def config_al(anahtar: str) -> int:
    con = db()
    row = con.execute("SELECT deger FROM config WHERE anahtar = ?", (anahtar,)).fetchone()
    con.close()
    return row[0] if row else 0

def config_set(anahtar: str, deger: int):
    con = db()
    con.execute("INSERT OR REPLACE INTO config (anahtar, deger) VALUES (?, ?)", (anahtar, deger))
    con.commit()
    con.close()

# ── Yetki ─────────────────────────────────────────────────
def is_admin(interaction: discord.Interaction) -> bool:
    rid = config_al("rol_admin")
    return rid != 0 and any(r.id == rid for r in interaction.user.roles)

def is_yetkili(interaction: discord.Interaction) -> bool:
    admin_id = config_al("rol_admin")
    mod_id   = config_al("rol_mod")
    return any(r.id in (admin_id, mod_id) for r in interaction.user.roles if r.id != 0)

async def yetki_reddet(interaction: discord.Interaction):
    await interaction.response.send_message(
        "Bu komutu kullanmak için yetkin yok.", ephemeral=True
    )

# ── DM gönderici (2 kere, etiketli) ──────────────────────
async def dm_gonder(guild: discord.Guild, rol_id: int, embed: discord.Embed) -> tuple[int, int]:
    if rol_id == 0:
        return 0, 0
    rol = guild.get_role(rol_id)
    if not rol:
        return 0, 0

    basarili = basarisiz = 0
    for uye in rol.members:
        if uye.bot:
            continue
        try:
            # Etiketli mesaj + embed, 2 kere
            for _ in range(2):
                await uye.send(content=uye.mention, embed=embed)
                await asyncio.sleep(1)
            basarili += 1
        except discord.Forbidden:
            basarisiz += 1
        await asyncio.sleep(0.5)

    return basarili, basarisiz

# ── Bot ───────────────────────────────────────────────────
intents = discord.Intents.default()
intents.members = True
bot = commands.Bot(command_prefix="!", intents=intents)
tree = bot.tree

@bot.event
async def on_ready():
    db_olustur()
    await tree.sync()
    print(f"Bot hazır: {bot.user}")

# ═══════════════════════════════════════════════════════
#  /config-rol
# ═══════════════════════════════════════════════════════
@tree.command(name="config-rol", description="Bot rol ID'lerini ayarla")
@app_commands.describe(rol_tipi="Hangi rolü ayarlıyorsun?", rol="Atanacak rol")
@app_commands.choices(rol_tipi=[
    app_commands.Choice(name="Admin rolü",            value="rol_admin"),
    app_commands.Choice(name="Mod rolü",              value="rol_mod"),
    app_commands.Choice(name="Savaş DM rolü",         value="rol_savas"),
    app_commands.Choice(name="Toplantı DM rolü",      value="rol_toplanti"),
    app_commands.Choice(name="Acil toplanma DM rolü", value="rol_acil"),
])
async def config_rol(interaction: discord.Interaction, rol_tipi: str, rol: discord.Role):
    mevcut_admin = config_al("rol_admin")
    if mevcut_admin != 0 and not is_admin(interaction):
        await yetki_reddet(interaction); return
    config_set(rol_tipi, rol.id)
    isimler = {
        "rol_admin":    "Admin rolü",
        "rol_mod":      "Mod rolü",
        "rol_savas":    "Savaş DM rolü",
        "rol_toplanti": "Toplantı DM rolü",
        "rol_acil":     "Acil toplanma DM rolü",
    }
    await interaction.response.send_message(
        f"**{isimler[rol_tipi]}** → {rol.mention} (`{rol.id}`) olarak ayarlandı.",
        ephemeral=True
    )

# ── /config-goster ────────────────────────────────────────
@tree.command(name="config-goster", description="Mevcut rol ayarlarını göster")
async def config_goster(interaction: discord.Interaction):
    if not is_admin(interaction):
        await yetki_reddet(interaction); return
    embed = discord.Embed(title="Bot Rol Ayarları", color=discord.Color.blurple())
    ayarlar = {
        "Admin rolü":            "rol_admin",
        "Mod rolü":              "rol_mod",
        "Savaş DM rolü":         "rol_savas",
        "Toplantı DM rolü":      "rol_toplanti",
        "Acil toplanma DM rolü": "rol_acil",
    }
    for isim, anahtar in ayarlar.items():
        rid = config_al(anahtar)
        if rid == 0:
            deger = "Ayarlanmamış"
        else:
            rol = interaction.guild.get_role(rid)
            deger = f"{rol.mention} (`{rid}`)" if rol else f"Silinmiş rol (`{rid}`)"
        embed.add_field(name=isim, value=deger, inline=False)
    await interaction.response.send_message(embed=embed, ephemeral=True)

# ═══════════════════════════════════════════════════════
#  /savas-duyuru
# ═══════════════════════════════════════════════════════
@tree.command(name="savas-duyuru", description="Savaş duyurusu gönder")
@app_commands.describe(
    mesaj = "Duyuru mesajı (örn: Herkes seslere geçsin, savaş başlıyor!)",
    not_  = "Ek bilgi (opsiyonel)"
)
async def savas_duyuru(interaction: discord.Interaction, mesaj: str, not_: str = ""):
    if not is_yetkili(interaction):
        await yetki_reddet(interaction); return

    await interaction.response.defer(ephemeral=True)

    embed = discord.Embed(
        title="⚔️  SAVAŞ DUYURUSU",
        description=mesaj,
        color=0xE03131
    )
    embed.add_field(
        name="━━━━━━━━━━━━━━━━━━━━",
        value="Hazırlan ve sesli kanala geç!",
        inline=False
    )
    if not_:
        embed.add_field(name="Not", value=not_, inline=False)
    embed.set_footer(text=f"Duyuran: {interaction.user.display_name}  •  {interaction.guild.name}")
    embed.set_thumbnail(url=interaction.guild.icon.url if interaction.guild.icon else discord.Embed.Empty)

    rol_id = config_al("rol_savas")
    basarili, basarisiz = await dm_gonder(interaction.guild, rol_id, embed)

    await interaction.followup.send(
        f"Savaş duyurusu gönderildi.\n"
        f"Ulaşılan: **{basarili}** kişi | Ulaşılamayan: **{basarisiz}** kişi (DM kapalı)",
        ephemeral=True
    )

# ═══════════════════════════════════════════════════════
#  /toplanti-duyuru
# ═══════════════════════════════════════════════════════
@tree.command(name="toplanti-duyuru", description="Toplantı duyurusu gönder")
@app_commands.describe(
    konu  = "Toplantı konusu",
    saat  = "Saat (örn: 21:00)",
    mesaj = "Ek mesaj (opsiyonel)",
)
async def toplanti_duyuru(interaction: discord.Interaction, konu: str, saat: str, mesaj: str = ""):
    if not is_yetkili(interaction):
        await yetki_reddet(interaction); return

    await interaction.response.defer(ephemeral=True)

    embed = discord.Embed(
        title="📋  TOPLANTI DUYURUSU",
        description=f"**{konu}** konulu toplantı düzenlenecek.",
        color=0x1971C2
    )
    embed.add_field(name="Saat", value=f"**{saat}**", inline=True)
    embed.add_field(
        name="━━━━━━━━━━━━━━━━━━━━",
        value="Toplantıya zamanında katıl!",
        inline=False
    )
    if mesaj:
        embed.add_field(name="Not", value=mesaj, inline=False)
    embed.set_footer(text=f"Duyuran: {interaction.user.display_name}  •  {interaction.guild.name}")
    embed.set_thumbnail(url=interaction.guild.icon.url if interaction.guild.icon else discord.Embed.Empty)

    rol_id = config_al("rol_toplanti")
    basarili, basarisiz = await dm_gonder(interaction.guild, rol_id, embed)

    await interaction.followup.send(
        f"Toplantı duyurusu gönderildi.\n"
        f"Ulaşılan: **{basarili}** kişi | Ulaşılamayan: **{basarisiz}** kişi (DM kapalı)",
        ephemeral=True
    )

# ═══════════════════════════════════════════════════════
#  /acil-duyuru  — defer öne alındı, timeout sorunu çözüldü
# ═══════════════════════════════════════════════════════
@tree.command(name="acil-duyuru", description="Acil toplanma duyurusu gönder")
@app_commands.describe(
    mesaj = "Acil durum mesajı",
    konum = "Toplanma yeri / koordinatı (opsiyonel)"
)
async def acil_duyuru(interaction: discord.Interaction, mesaj: str, konum: str = ""):
    if not is_yetkili(interaction):
        await yetki_reddet(interaction); return

    # Hemen defer et — uzun işlemler için zaman aşımını önler
    await interaction.response.defer(ephemeral=True)

    embed = discord.Embed(
        title="🚨  ACİL TOPLANMA",
        description=mesaj,
        color=0xF08C00
    )
    if konum:
        embed.add_field(name="Konum", value=konum, inline=False)
    embed.add_field(
        name="━━━━━━━━━━━━━━━━━━━━",
        value="Hemen sesli kanala geç!",
        inline=False
    )
    embed.set_footer(text=f"Duyuran: {interaction.user.display_name}  •  {interaction.guild.name}")
    embed.set_thumbnail(url=interaction.guild.icon.url if interaction.guild.icon else discord.Embed.Empty)

    rol_id = config_al("rol_acil")

    if rol_id == 0:
        await interaction.followup.send(
            "Acil toplanma rolü henüz ayarlanmamış. `/config-rol` ile ayarla.",
            ephemeral=True
        )
        return

    rol = interaction.guild.get_role(rol_id)
    if not rol:
        await interaction.followup.send(
            f"Rol bulunamadı (`{rol_id}`). `/config-rol` ile tekrar ayarla.",
            ephemeral=True
        )
        return

    basarili, basarisiz = await dm_gonder(interaction.guild, rol_id, embed)

    await interaction.followup.send(
        f"Acil duyuru gönderildi.\n"
        f"Ulaşılan: **{basarili}** kişi | Ulaşılamayan: **{basarisiz}** kişi (DM kapalı)",
        ephemeral=True
    )

# ── Başlat ────────────────────────────────────────────────
bot.run(TOKEN)