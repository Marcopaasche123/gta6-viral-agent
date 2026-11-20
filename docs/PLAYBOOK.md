# Playbook de publicación: Leonida Clips

## Campañas activas (Content Rewards)

| id | Campaña | Tipo | Reglas clave | Reglas completas |
|---|---|---|---|---|
| 1d2bcb00 | Kai Cenat $10K GTA 6 Pool (Clipped & Shipped) | Pool, MVR 750K | #KaiCenat, sin logos, Kai como foco | [1d2bcb00.txt](campaigns/1d2bcb00.txt) |
| a5c63fad | LACY GTA VI Marathon Pool (Reach) | Pool, MVR 750K | #LACY + nombre LACY en caption o pantalla; sin logos ni collab posts; **una infracción = ban de todo Reach** | [a5c63fad.txt](campaigns/a5c63fad.txt) |
| 2eaa14fb | KreekCraft GTA 6 Clipping (ClipLaunch) | CPM $1, máximo $300/clip | Logo `assets/kreekcraft_overlay.png` visible todo el clip; caption "Watch KreekCraft on YouTube and Twitch" + #GTA6 #KreekCraft #GrandTheftAutoVI; ≥40% del público de US/UK/CA/AU; engagement ≥0.8% | [2eaa14fb.txt](campaigns/2eaa14fb.txt) |

## Flujo por clip

1. **Corte**: `python -m gta6agent peaks <VOD> --rules <id8>` encuentra los picos de reacción. Se edita en Ssemble: Cut a 20–35 s empezando en el pico, hook de 2 líneas y overlay si la campaña lo pide.
2. **Publicar desde el móvil** (warmup de KreekCraft: primeras 10 o más publicaciones sin programar) en TikTok, IG Reels y YT Shorts.
   - TikTok e IG: el caption completo.
   - YT: título ≤100 caracteres (hook + 2 hashtags) y **caption completo en la descripción**. Si no, se pierden hashtags obligatorios.
3. **Verificar cada post**:
   - YT: `curl youtube.com/shorts/<id>` → `title` / `shortDescription`.
   - TikTok: resolver `vm.tiktok.com` → `"desc"`.
   - IG: `og:title` con sesión iniciada.
4. **Enviar en menos de 30 minutos** en https://contentrewards.com (Discover → campaña → Submit), un envío por plataforma. Los envíos y su estado se ven en https://contentrewards.com/c/submissions, no en la app de Whop.
5. **Analíticas**: cuando un clip pasa el mínimo de vistas, grabar la pantalla del móvil empezando en la pantalla de inicio y abriendo la app desde la App Store.

## Horarios

Publicar de tarde a noche (hora de España). Así entra la tarde de EE. UU., necesaria para el 40% de público US/UK/CA/AU. Separar los posts unos 45 minutos y no coincidir con los posts programados en Ssemble.
