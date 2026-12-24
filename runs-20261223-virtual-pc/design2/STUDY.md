# What established software does, and what we take from it

Looked at on 23 December 2026: the makers' own pictures of Termius, La Terminal, Prompt, Blink, Secure ShellFish, Warp, VS Code, Jump Desktop, Screens, RustDesk, AnyDesk, TeamViewer, Windows App, Steam Link, Parsec, Tailscale, UniFi, Synology DS file, Linear and Raycast, and Microsoft's Mica and Acrylic. They lie in `references/`. Apple's rules for glass were read (Human Interface Guidelines, Materials), not seen as pictures. Not seen: Chrome Remote Desktop (needs a login), Ghostty, Grafana, Portainer and Vercel (their pages show no screen of the product without scripts).

## What the good ones have in common

1. **One neutral ground, one accent.** Linear, Warp, Raycast and UniFi are grey. Colour is a state, never a surface. The brand colour lies on one button at most.
2. **The tools are quieter than the content.** Linear says so itself: the sidebar is a few steps dimmer than the work, with fewer lines and smaller icons.
3. **Glass only for what lies above.** Apple, Linear and Windows use it for bars, menus and sheets over moving content, never for the content. Windows has two kinds: Mica, a still tint of the wallpaper for the ground, and Acrylic, a live blur for what comes and goes.
4. **Little size, much order.** Text of 13 to 17 px, two weights, no display face. Order comes from alignment and spacing.
5. **A row says how things stand** (UniFi, Tailscale): name on the left, value on the right, a dot only when it means something.

## What we take from which

| From | The idea |
|---|---|
| Screens, Windows App | a PC is recognised by its own picture, not by a painted card |
| Windows (Mica) | the glass shows a still, blurred copy of the PC's desktop: transparent, and it costs a phone nothing |
| Linear | dim tools, a floating bar at the bottom, a light edge of one pixel |
| Warp | terminals as a list with path and state; Claude Code fills its tile |
| VS Code | tabs, tiles, find at the top right, a line of state below |
| Termius, La Terminal, Termux | one row of keys over the keyboard; more by swiping |
| Prompt | the terminal goes to the very edge; nothing takes lines away from it |
| UniFi | figures with a thin line of the last minute, no gauges |

## What nobody solves well on a phone

- **The picture against the mouse.** RustDesk, Jump and AnyDesk lay the pointer, round menus and keys over the picture and hide what one works on. Nobody has an edge to move. That is his own idea, and it is the strongest feature here.
- **Reading a big screen.** A 1080p monitor is 219 px high on a phone, and its text cannot be read. When he pulls the edge down, our picture does not only get room: it comes closer and follows the pointer, with a small map of the whole.
- **Two machines at once.** Everybody shows a list and then one session. Nobody lets one see at a glance which machine one is on.
- **Columns.** Terminal apps show about 45 columns beside the keyboard. A narrow face (Iosevka, half an em) shows 60 at the same height of the letters.

## Rules for the glass, in all three directions

- **The ground** is a picture of 480 x 270 px, blurred once on the device from the last frame. Panes on it are plain half-transparent colours. This is no live blur and runs on every phone.
- **Live blur** (`backdrop-filter`) only on bars and sheets over a list that scrolls: at most two at once, never over the live picture and never on something that is being dragged.
- **Over the live picture** a pane is at least 70 % dense. Text on it keeps 4.5:1 even over a white window.
- **Reduced transparency, or a weak graphics chip** (measured once at the start): the same panes at 96 to 100 %, without blur. The order, the edges and the signs stay the same.
