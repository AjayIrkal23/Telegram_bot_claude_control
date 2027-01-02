// Telegram's side of its own script, for the pictures and the end-to-end tests: it answers what the app asks of the client. With a
// frame it also says that client's safe areas and draws what the client draws around the page (visual-check.md 5).

const colours = (bg, secondary, header, text, hint, link, button, over = {}) => ({
  bg_color: bg, secondary_bg_color: secondary, section_bg_color: bg, header_bg_color: header, text_color: text, hint_color: hint, link_color: link,
  button_color: button, button_text_color: '#ffffff', destructive_text_color: '#cc2929', section_separator_color: '#d9d9d9', ...over,
});
const night = { destructive_text_color: '#ff6b6b', section_separator_color: '#111921' };

/** Telegram Desktop's colours: what a stage without a frame uses. */
export const THEMES = {
  light: colours('#ffffff', '#f0f0f0', '#ffffff', '#222222', '#a8a8a8', '#2678b6', '#50a8eb'),
  dark: colours('#17212b', '#0e1621', '#17212b', '#f5f5f5', '#708499', '#6ab3f3', '#5288c1', night),
};

const ANDROID = 'Mozilla/5.0 (Linux; Android 16; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Mobile Safari/537.36';
const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 26_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148';

const web = (dark) => ({
  window: 'narrow', safe: [0, 0], head: 56, light: colours('#ffffff', '#f4f4f5', '#ffffff', '#000000', '#707579', '#1f73c2', '#3390ec'),
  dark: colours('#212121', dark, '#212121', '#ffffff', '#aaaaaa', '#a59cf0', '#8774e1', night),
});

/** The five clients: `window` a key of the stage's SIZES, `safe` the top and bottom that the device takes, `head` the client's own bar. */
export const FRAMES = {
  android: {
    window: 'phone', safe: [24, 0], head: 48, agent: ANDROID, light: colours('#ffffff', '#f0f0f0', '#ffffff', '#000000', '#999999', '#2678b6', '#50a8eb'),
    dark: colours('#212d3b', '#151e27', '#242d39', '#ffffff', '#7d8b99', '#6ab3f3', '#5288c1', night),
  },
  ios: {
    window: 'phone', safe: [47, 34], head: 46, agent: IPHONE, light: colours('#ffffff', '#efeff4', '#f8f8f8', '#000000', '#8e8e93', '#0066d6', '#007aff'),
    dark: colours('#000000', '#000000', '#1c1c1d', '#ffffff', '#98989e', '#4a95ff', '#3e88f7', { ...night, section_bg_color: '#1c1c1d' }),
  },
  tdesktop: { window: 'narrow', safe: [0, 0], head: 46, ...THEMES },
  weba: web('#0f0f0f'),
  webk: web('#181818'),
};

/** Runs in the page before its own script, so it holds all that it needs. `frame`: one of FRAMES, or none for a page as big as the window. */
export function telegram({ theme, frame } = {}) {
  const look = theme ?? { bg_color: '#ffffff', section_bg_color: '#ffffff', header_bg_color: '#ffffff', text_color: '#222222', link_color: '#2678b6', destructive_text_color: '#cc2929', button_color: '#2678b6', button_text_color: '#ffffff' };
  const events = window.telegramEvents = [];
  const phone = /Android|iPhone/.test(navigator.userAgent);
  const bio = window.telegramBio = { token: localStorage.getItem('e2e.bio') ?? '', access: true, finger: true };
  const answer = (type, data) => setTimeout(() => window.Telegram.WebView.receiveEvent(type, data), 0);
  const info = () => answer('biometry_info_received', { available: phone, type: 'finger', access_requested: true, access_granted: bio.access, token_saved: Boolean(bio.token), device_id: 'x' });
  const inset = (top, bottom) => ({ top, bottom, left: 0, right: 0 });
  const bar = { back: false, main: null, second: null };
  const foot = () => (bar.main || bar.second ? 66 : 0);
  const make = (tag, css, text = '') => Object.assign(document.createElement(tag), { style: css, textContent: text });

  /** The client's own bar with its back button, and below the page its main and second button. */
  const paint = () => {
    if (!document.body) { addEventListener('DOMContentLoaded', paint, { once: true }); return; }
    document.querySelectorAll('[data-stage=frame]').forEach((old) => old.remove());
    const [top, bottom] = frame.safe;
    const strip = (css) => {
      const one = make('div', `position:fixed;left:0;right:0;display:flex;align-items:center;gap:8px;box-sizing:border-box;z-index:2147483646;background:${look.header_bg_color};color:${look.text_color};font:600 15px system-ui;${css}`);
      one.dataset.stage = 'frame';
      document.documentElement.append(one);
      return one;
    };
    const head = strip(`top:0;height:${top + frame.head}px;padding:${top}px 8px 0;justify-content:space-between`);
    const tool = 'min-width:44px;height:44px;border:0;background:none;color:inherit;font:500 15px system-ui';
    const left = make('button', tool, bar.back ? '‹ Back' : '✕ Close');
    if (bar.back) left.onclick = () => answer('back_button_pressed');
    head.append(left, make('span', '', 'Ajay\'s PCs'), make('span', 'width:44px;text-align:center', '⋮'));
    if (!foot()) return;          // below the page a phone only shows its indicator: the page goes on there
    const below = strip(`bottom:0;height:${foot() + bottom}px;padding:8px 12px ${8 + bottom}px`);
    for (const [name, one] of [['secondary', bar.second], ['main', bar.main]]) {
      if (!one) continue;
      const button = make('button', `flex:1;height:50px;border:0;border-radius:10px;font:600 15px system-ui;background:${one.color || look.button_color};color:${one.text_color || look.button_text_color};opacity:${one.is_active === false ? 0.5 : 1}`, one.is_progress_visible ? '…' : one.text);
      button.onclick = () => answer(`${name}_button_pressed`);
      below.append(button);
    }
  };

  /** Telegram's popup: it lies over the page until one of its buttons is tapped. */
  const popup = ({ title, message, buttons }) => {
    const box = make('dialog', `border:0;border-radius:12px;padding:20px;width:min(300px,86vw);box-sizing:border-box;background:${look.section_bg_color};color:${look.text_color};font:15px/1.4 system-ui`);
    const close = (id) => { box.close(); box.remove(); answer('popup_closed', id ? { button_id: id } : {}); };
    box.addEventListener('cancel', () => close(''));
    if (title) box.append(make('h2', 'margin:0 0 8px;font-size:17px', title));
    box.append(make('p', 'margin:0 0 12px;white-space:pre-wrap', message));
    const row = make('div', 'display:flex;justify-content:flex-end;flex-wrap:wrap;gap:4px');
    for (const { id, type, text } of buttons) {
      const button = make('button', `min-width:64px;min-height:44px;padding:0 12px;border:0;background:none;font:600 15px system-ui;color:${type === 'destructive' ? look.destructive_text_color : look.link_color}`, text || { cancel: 'Cancel', close: 'Close' }[type] || 'OK');
      button.onclick = () => close(id ?? '');
      row.append(button);
    }
    box.append(row);
    document.documentElement.append(box);
    box.showModal();
  };

  const own = {
    web_app_biometry_get_info: info,
    web_app_biometry_request_auth: () => answer('biometry_auth_requested', bio.finger ? { status: 'authorized', token: bio.token } : { status: 'failed' }),
    web_app_biometry_update_token: ({ token }) => {
      bio.token = token;
      localStorage.setItem('e2e.bio', token);
      answer('biometry_token_updated', { status: token ? 'updated' : 'removed' });
    },
    web_app_open_popup: (args) => { window.telegramPopup = args; popup(args); },
    web_app_read_text_from_clipboard: ({ req_id }) => answer('clipboard_text_received', { req_id, data: '' }),
  };
  const framed = {
    web_app_request_theme: () => answer('theme_changed', { theme_params: look }),
    web_app_request_safe_area: () => answer('safe_area_changed', inset(...frame.safe)),
    web_app_request_content_safe_area: () => answer('content_safe_area_changed', inset(frame.head, foot())),
    web_app_request_fullscreen: () => answer('fullscreen_changed', { is_fullscreen: true }),
    web_app_exit_fullscreen: () => answer('fullscreen_changed', { is_fullscreen: false }),
    web_app_setup_back_button: ({ is_visible }) => { bar.back = is_visible; paint(); },
    web_app_setup_main_button: (args) => { bar.main = args.is_visible ? args : null; paint(); framed.web_app_request_content_safe_area(); },
    web_app_setup_secondary_button: (args) => { bar.second = args.is_visible ? args : null; paint(); framed.web_app_request_content_safe_area(); },
  };
  window.TelegramWebviewProxy = {
    postEvent: (type, data) => {
      const args = data ? JSON.parse(data) : null;
      events.push([type, args]);
      own[type]?.(args ?? {});
      if (frame) framed[type]?.(args ?? {});
    },
  };
  if (frame) paint();
}
