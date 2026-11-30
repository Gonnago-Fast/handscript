/*
 * HandScript Handwriting Font – Obsidian plugin (desktop only)
 *
 * Takes the handwriting font that the HandScript app keeps up to date in its data
 * folder (fonts/Handwriting.ttf) and
 *   1. loads it into Obsidian right away as the font family "Handwriting", and
 *   2. installs it as a per-user system font, so "Handwriting" shows up in
 *      Settings → Appearance → Font (and in every other program).
 * When the handwriting changes in the app, the font here updates automatically.
 * If there is no handwriting yet, the plugin asks you to create one in HandScript.
 */
"use strict";

const { Plugin, PluginSettingTab, Setting, Modal, Notice } = require("obsidian");
const fs = require("fs");
const path = require("path");
const os = require("os");
const crypto = require("crypto");
const cp = require("child_process");

const FAMILY = "Handwriting";
const RELEASES = "https://github.com/Gonnago-Fast/handscript/releases/latest";
const SYS_PREFIX = "HandScript-Handwriting";
const REG_KEY = "HKCU\\Software\\Microsoft\\Windows NT\\CurrentVersion\\Fonts";
const REG_VALUE = "Handwriting (TrueType)";

const DEFAULTS = { installSystemFont: true, appCommand: "", promptedNoFont: false, announced: false };

function dataDir() {
  const home = os.homedir();
  if (process.platform === "win32")
    return path.join(process.env.APPDATA || path.join(home, "AppData", "Roaming"), "HandScript", "HandScript");
  if (process.platform === "darwin")
    return path.join(home, "Library", "Application Support", "HandScript", "HandScript");
  return path.join(process.env.XDG_DATA_HOME || path.join(home, ".local", "share"), "HandScript", "HandScript");
}
const fontPath = () => path.join(dataDir(), "fonts", "Handwriting.ttf");
const infoPath = () => path.join(dataDir(), "fonts", "info.json");

function readJson(p) {
  try { return JSON.parse(fs.readFileSync(p, "utf8")); } catch (e) { return null; }
}

function hasProfiles() {
  try { return fs.readdirSync(path.join(dataDir(), "profiles")).some((f) => f.endsWith(".json")); }
  catch (e) { return false; }
}

function run(cmd, args) {
  return new Promise((resolve) => {
    cp.execFile(cmd, args, { timeout: 120000, windowsHide: true }, (err, stdout, stderr) =>
      resolve({ ok: !err, out: String(stdout || ""), err: String(stderr || (err && err.message) || "") }));
  });
}

function systemFontDir() {
  const home = os.homedir();
  if (process.platform === "win32")
    return path.join(process.env.LOCALAPPDATA || path.join(home, "AppData", "Local"), "Microsoft", "Windows", "Fonts");
  if (process.platform === "darwin") return path.join(home, "Library", "Fonts");
  return path.join(process.env.XDG_DATA_HOME || path.join(home, ".local", "share"), "fonts");
}

module.exports = class HandScriptFontPlugin extends Plugin {
  async onload() {
    this.settings = Object.assign({}, DEFAULTS, await this.loadData());
    this.fontFaces = new Map();   // document -> FontFace
    this.loadedHash = null;
    this.busy = false;
    this.addSettingTab(new HandScriptSettingTab(this.app, this));
    this.addCommand({ id: "reload-font", name: "Reload handwriting font", callback: () => this.refresh(true, true) });
    this.addCommand({ id: "open-handscript", name: "Open HandScript", callback: () => this.openApp() });
    // fonts are per window: also add it to pop-out windows
    this.registerEvent(this.app.workspace.on("window-open", (win) => this.addFaceTo(win.doc)));
    this.app.workspace.onLayoutReady(() => this.refresh(true));
    this.registerInterval(window.setInterval(() => this.refresh(false), 5000));
    // whichever Obsidian window is in front (main, pop-out, settings) gets the font as well
    this.registerInterval(window.setInterval(() => this.ensureFaceIn(window.activeDocument), 1000));
  }

  onunload() {
    for (const [doc, face] of this.fontFaces) { try { doc.fonts.delete(face); } catch (e) { /* window closed */ } }
    this.fontFaces.clear();
  }

  async save() { await this.saveData(this.settings); }

  /** The command that starts HandScript: from settings, or from the app's own app.json. */
  appCommand() {
    const custom = (this.settings.appCommand || "").trim();
    if (custom) return [custom];
    const info = readJson(path.join(dataDir(), "app.json"));
    if (info && Array.isArray(info.command) && info.command.length && fs.existsSync(info.command[0])) return info.command;
    return null;
  }

  openApp() {
    const cmd = this.appCommand();
    if (!cmd) { window.open(RELEASES); new Notice("HandScript wasn't found on this computer. Download it, start it once, and your font appears here."); return false; }
    try {
      const child = cp.spawn(cmd[0], cmd.slice(1), { detached: true, stdio: "ignore", windowsHide: false });
      child.on("error", (e) => new Notice("Couldn't start HandScript: " + e.message));
      child.unref();
      return true;
    } catch (e) { new Notice("Couldn't start HandScript: " + e.message); return false; }
  }

  /** Ask the app to (re)build fonts/Handwriting.ttf. */
  async exportFromApp() {
    const cmd = this.appCommand();
    if (!cmd) return false;
    const r = await run(cmd[0], cmd.slice(1).concat(["--export-font"]));
    return r.ok && fs.existsSync(fontPath());
  }

  async refresh(first, manual) {
    if (this.busy) return;
    this.busy = true;
    try {
      let bytes = null;
      try { bytes = fs.readFileSync(fontPath()); } catch (e) { /* not there yet */ }
      if (!bytes && first && hasProfiles() && (await this.exportFromApp())) {
        bytes = fs.readFileSync(fontPath());     // handwriting exists, the app just made the font
      }
      if (!bytes) {
        if (first && (manual || !this.settings.promptedNoFont)) {
          this.settings.promptedNoFont = true;
          await this.save();
          new CreateFontModal(this.app, this, hasProfiles()).open();
        }
        return;
      }
      const hash = crypto.createHash("sha1").update(bytes).digest("hex").slice(0, 10);
      if (hash === this.loadedHash) { if (manual) new Notice("The Handwriting font is up to date."); return; }
      const wasLoaded = this.loadedHash !== null;
      await this.loadFace(bytes);
      this.loadedHash = hash;
      let installed = false;
      if (this.settings.installSystemFont) installed = await this.installSystemFont(bytes, hash);
      if (this.settings.promptedNoFont || !this.settings.announced) {
        this.settings.promptedNoFont = false;
        this.settings.announced = true;
        await this.save();
        new Notice("Your \"Handwriting\" font is ready. Choose it in Settings → Appearance → Font"
          + (installed ? " (restart Obsidian once if it isn't listed yet)." : "."), 12000);
      } else if (wasLoaded || manual) {
        new Notice("Handwriting font updated from HandScript.");
      }
    } catch (e) {
      console.error("HandScript font:", e);
      if (manual) new Notice("Couldn't load the Handwriting font: " + e.message);
    } finally {
      this.busy = false;
    }
  }

  async loadFace(bytes) {
    const buf = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
    this.faceSource = buf;
    const docs = new Set([document]);
    this.app.workspace.iterateAllLeaves((leaf) => { const d = leaf.view && leaf.view.containerEl && leaf.view.containerEl.doc; if (d) docs.add(d); });
    for (const d of this.fontFaces.keys()) docs.add(d);   // windows that already had the old version
    for (const d of docs) { try { await this.addFaceTo(d); } catch (e) { this.fontFaces.delete(d); } }
  }

  /** Obsidian opens some things (e.g. Settings) in separate windows: give them the font too. */
  ensureFaceIn(doc) {
    if (doc && this.faceSource && !this.fontFaces.has(doc)) this.addFaceTo(doc).catch(() => this.fontFaces.delete(doc));
  }

  async addFaceTo(doc) {
    if (!this.faceSource || !doc || !doc.fonts) return;
    for (const d of [...this.fontFaces.keys()]) if (!d.defaultView) this.fontFaces.delete(d);  // closed windows
    const win = doc.defaultView || window;
    const face = new win.FontFace(FAMILY, this.faceSource.slice(0));
    await face.load();
    const old = this.fontFaces.get(doc);
    if (old) doc.fonts.delete(old);
    doc.fonts.add(face);
    this.fontFaces.set(doc, face);
  }

  /** Per-user system install so "Handwriting" appears in Obsidian's font list. */
  async installSystemFont(bytes, hash) {
    const dir = systemFontDir();
    try { fs.mkdirSync(dir, { recursive: true }); } catch (e) { return false; }
    const name = process.platform === "win32" ? `${SYS_PREFIX}-${hash}.ttf` : `${SYS_PREFIX}.ttf`;
    const target = path.join(dir, name);
    try {
      if (!fs.existsSync(target)) fs.writeFileSync(target, bytes);
      else if (process.platform !== "win32") fs.writeFileSync(target, bytes);
    } catch (e) { console.warn("HandScript font: couldn't write system font", e); return false; }
    if (process.platform === "win32") {
      // a font file that Windows has loaded can't be overwritten, so every version gets its own file
      const r = await run("reg", ["add", REG_KEY, "/v", REG_VALUE, "/t", "REG_SZ", "/d", target, "/f"]);
      if (!r.ok) { console.warn("HandScript font: reg add failed", r.err); return false; }
      this.cleanupOldWindowsFonts(dir, name);
    } else if (process.platform === "linux") {
      run("fc-cache", ["-f", dir]);
    }
    return true;
  }

  cleanupOldWindowsFonts(dir, keep) {
    try {
      for (const f of fs.readdirSync(dir)) {
        if (f.startsWith(SYS_PREFIX) && f !== keep) { try { fs.unlinkSync(path.join(dir, f)); } catch (e) { /* in use until next login */ } }
      }
    } catch (e) { /* ignore */ }
  }

  async removeSystemFont() {
    const dir = systemFontDir();
    if (process.platform === "win32") await run("reg", ["delete", REG_KEY, "/v", REG_VALUE, "/f"]);
    try {
      for (const f of fs.readdirSync(dir)) if (f.startsWith(SYS_PREFIX)) { try { fs.unlinkSync(path.join(dir, f)); } catch (e) { /* in use */ } }
    } catch (e) { /* ignore */ }
    if (process.platform === "linux") run("fc-cache", ["-f", dir]);
  }
};

class CreateFontModal extends Modal {
  constructor(app, plugin, profilesExist) { super(app); this.plugin = plugin; this.profilesExist = profilesExist; }
  onOpen() {
    const { contentEl } = this;
    contentEl.addClass("handscript-modal");
    contentEl.createEl("h2", { text: "Create your handwriting font" });
    const known = !!this.plugin.appCommand();
    let text;
    if (this.profilesExist)
      text = "HandScript has your handwriting, but no shared font yet. Update HandScript to version 1.2 or newer and open it once. The \"Handwriting\" font then appears here automatically.";
    else if (known)
      text = "You haven't created your handwriting yet. Open HandScript and write each letter a few times, or print the template and import a photo of it. Your \"Handwriting\" font then appears here automatically.";
    else
      text = "This plugin uses the free HandScript app to turn your handwriting into a font. Download HandScript, start it, and write each letter a few times (or import a photo of a filled-in paper template). Your \"Handwriting\" font then appears here automatically.";
    contentEl.createEl("p", { text });
    const row = contentEl.createDiv("handscript-buttons");
    if (known) {
      const open = row.createEl("button", { text: "Open HandScript", cls: "mod-cta" });
      open.onclick = () => { this.plugin.openApp(); this.close(); };
    }
    const dl = row.createEl("button", { text: known ? "Download latest version" : "Download HandScript", cls: known ? "" : "mod-cta" });
    dl.onclick = () => { window.open(RELEASES); this.close(); };
    const later = row.createEl("button", { text: "Later" });
    later.onclick = () => this.close();
  }
  onClose() { this.contentEl.empty(); }
}

class HandScriptSettingTab extends PluginSettingTab {
  constructor(app, plugin) { super(app, plugin); this.plugin = plugin; }
  display() {
    const { containerEl } = this;
    containerEl.empty();
    this.plugin.ensureFaceIn(containerEl.ownerDocument);   // Settings may be its own window
    const info = readJson(infoPath());
    const exists = fs.existsSync(fontPath());
    containerEl.createEl("p", {
      cls: "handscript-status",
      text: exists
        ? `Font "Handwriting" from your HandScript profile "${(info && info.profile) || "?"}"`
          + (info && info.characters ? `, ${info.characters} characters` : "")
          + (info && info.updated ? `, updated ${new Date(info.updated * 1000).toLocaleString()}` : "") + "."
          + "\nChoose it in Settings → Appearance → Font."
        : "No handwriting font found yet. Create your handwriting in HandScript.",
    });
    if (exists) containerEl.createDiv({ cls: "handscript-sample", text: "The quick brown fox – Grüße, 0123456789!" });

    new Setting(containerEl).setName("Open HandScript").setDesc("Change your handwriting. The font here updates automatically.")
      .addButton((b) => b.setButtonText("Open").onClick(() => this.plugin.openApp()))
      .addButton((b) => b.setButtonText("Reload font").onClick(async () => { await this.plugin.refresh(true, true); this.display(); }));

    new Setting(containerEl).setName("Show in the font list")
      .setDesc("Installs the font for your user account so \"Handwriting\" appears in Obsidian's font selection (and in other programs). Restart Obsidian once after the first install.")
      .addToggle((t) => t.setValue(this.plugin.settings.installSystemFont).onChange(async (v) => {
        this.plugin.settings.installSystemFont = v;
        await this.plugin.save();
        if (v) { this.plugin.loadedHash = null; await this.plugin.refresh(false); }
      }))
      .addButton((b) => b.setButtonText("Remove from system").setWarning().onClick(async () => {
        this.plugin.settings.installSystemFont = false;
        await this.plugin.save();
        await this.plugin.removeSystemFont();
        new Notice("Removed the Handwriting font from your system fonts. It stays available inside Obsidian.");
        this.display();
      }));

    new Setting(containerEl).setName("HandScript program (optional)")
      .setDesc("Only needed if HandScript can't be found automatically: the full path to HandScript.exe / HandScript.")
      .addText((t) => t.setPlaceholder("found automatically").setValue(this.plugin.settings.appCommand).onChange(async (v) => {
        this.plugin.settings.appCommand = v.trim();
        await this.plugin.save();
      }));
  }
}
