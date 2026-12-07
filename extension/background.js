// Derkenar: içeriği alır ve native host (Python) ile programa iletir.
const HOST = "com.derkenar.host";
const api = globalThis.browser ?? globalThis.chrome;
const msg = (key) => api.i18n.getMessage(key);

async function setupMenus() {
  await api.contextMenus.removeAll();
  {
    api.contextMenus.create({ id: "wk", title: "Derkenar", contexts: ["page", "selection"] });
    api.contextMenus.create({ id: "wk-file", parentId: "wk", title: msg("menuSaveFile") + "\tAlt+Shift+S", contexts: ["page", "selection"] });
    api.contextMenus.create({ id: "wk-append", parentId: "wk", title: msg("menuSaveAppend") + "\tAlt+Shift+A", contexts: ["page", "selection"] });
  }
}
api.runtime.onInstalled.addListener(setupMenus);
api.runtime.onStartup?.addListener(setupMenus);

// Sayfada çalışır: seçim varsa seçimin HTML'ini, yoksa sayfanın tamamını döndürür.
function grabPage() {
  const sel = window.getSelection();
  let selHtml = "", selText = "";
  if (sel && sel.rangeCount && !sel.isCollapsed) {
    const div = document.createElement("div");
    for (let i = 0; i < sel.rangeCount; i++) div.appendChild(sel.getRangeAt(i).cloneContents());
    selHtml = div.innerHTML;
    selText = sel.toString();
  }
  // girdi alanlarındaki seçim
  const el = document.activeElement;
  if (!selText && el && (el.tagName === "TEXTAREA" || (el.tagName === "INPUT" && el.type === "text"))) {
    selText = el.value.substring(el.selectionStart, el.selectionEnd);
  }
  if (selText.trim()) {
    return { kind: "selection", html: selHtml || null, text: selText, url: location.href, title: document.title };
  }
  return { kind: "page", html: document.documentElement.outerHTML, text: null, url: location.href, title: document.title };
}

function notify(title, message) {
  api.notifications.create({ type: "basic", iconUrl: api.runtime.getURL("icons/icon-128.png"), title, message });
}

async function save(tab, mode) {
  if (!tab?.id) return;
  let capture;
  try {
    const [res] = await api.scripting.executeScript({ target: { tabId: tab.id }, func: grabPage });
    capture = res?.result;
  } catch (e) {
    notify("Derkenar", msg("errNoAccess"));
    return;
  }
  if (!capture) return;
  try {
    const reply = await api.runtime.sendNativeMessage(HOST, { cmd: "save", mode, capture });
    if (!reply?.ok) notify(msg("errSaveTitle"), reply?.error || msg("errUnknown"));
    else if (reply.path) notify(msg("saved"), reply.path);   // tepsi uygulaması yoksa; varsa o bildirir
  } catch (e) {
    notify(msg("errNoHostTitle"), msg("errNoHost") + " (" + (e?.message || e) + ")");
  }
}

api.contextMenus.onClicked.addListener((info, tab) => {
  if (info.menuItemId === "wk-file") save(tab, "file");
  if (info.menuItemId === "wk-append") save(tab, "append");
});
api.commands.onCommand.addListener((command, tab) => {
  const run = (t) => save(t, command === "save-append" ? "append" : "file");
  if (tab) run(tab);
  else api.tabs.query({ active: true, currentWindow: true }).then(([t]) => run(t));
});
api.action.onClicked.addListener((tab) => save(tab, null));
