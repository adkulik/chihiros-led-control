/*
 * Chihiros dosing pump card, served by the Chihiros integration.
 *
 *   type: custom:chihiros-pump-card
 *   device: <device id of a Chihiros dosing pump>
 *   title: optional heading (default: the device name)
 *   colors: optional list of channel colors, e.g. ["#0d9488", "#7c3aed"]
 *
 * The integration tells the card which entity plays which part on each channel
 * (websocket command chihiros/pump_entities); the card reads their states and
 * calls their services, so it works with any channel count and schedule type.
 */

const COLORS = ["#0d9488", "#7c3aed", "#2563eb", "#db2777", "#ca8a04", "#ea580c", "#0891b2", "#65a30d"];
const LOW = 0.2;
const RING = 2 * Math.PI * 26;

const TEXT = {
  hu: {
    channels: (n) => `${n} csatorna`,
    dosedToday: (ml) => `ma ${ml} mL adagolva`,
    unavailable: "Nem elérhető",
    available: "Elérhető",
    unavailableNote: "A pumpa most nem érhető el Bluetooth-on. Az ütemezés a pumpán fut tovább; a gombok újra működnek, amint visszajön.",
    pump: (n) => `${n}. pumpa`,
    unnamed: "Nincs megnevezve",
    noSize: "Tartályméret nincs megadva",
    lasts: (d) => `elég még ${d} napig`,
    lastsLow: (d) => `elég még ${d} napig – hamarosan tölteni kell`,
    off: "Ütemezés kikapcsolva",
    everyHour: (ml, m) => `óránként ${ml} mL, minden óra ${m}. percében`,
    perDay: (ml) => `${ml} mL/nap`,
    doses: (n) => `${n} adag`,
    between: (a, b, n) => `${a}–${b} között ${n} adag`,
    draft: (type) => `A(z) „${type}” típus még nincs a pumpára írva: a pumpán az előző program fut. Nyisd meg a beállításokat, és add meg, ami hiányzik.`,
    doseNow: (ml) => `Adagolás most · ${ml} mL`,
    refilled: "Feltöltöttem",
    refillConfirm: (name) => `Feltöltötted a(z) ${name} tartályát? A szint a tartály méretére áll vissza.`,
    settings: (n) => `${n}. pumpa beállításai`,
    back: "Vissza",
    liquid: "Folyadék neve",
    type: "Ütemezés típusa",
    days: "Napok",
    doseTime: "Adagolás ideje",
    dailyDose: "Napi mennyiség (mL)",
    hourlyMinute: "Perc minden órában",
    time: "Időpont",
    amount: "Mennyiség (mL)",
    unusedSlot: "0 mL = nem használt időpont.",
    total: (ml) => `Napi összesen: ${ml} mL`,
    start: "Kezdete",
    end: "Vége",
    count: "Adag",
    containerSize: "Tartály mérete (mL)",
    manualDose: "Kézi adag (mL)",
    loading: "A típus mezői betöltés alatt – a Home Assistant kb. fél percen belül megjeleníti őket.",
    liveNote: "Bekapcsolt ütemezésnél minden változás azonnal a pumpára kerül.",
    switchLabel: (n, on) => `${n}. pumpa ütemezése ${on ? "be" : "ki"}`,
    noDevice: "Válassz egy Chihiros adagolópumpát a kártya beállításaiban.",
    notFound: "Ez az eszköz nem Chihiros adagolópumpa, vagy még nem töltődött be.",
  },
  en: {
    channels: (n) => `${n} channels`,
    dosedToday: (ml) => `${ml} mL dosed today`,
    unavailable: "Unavailable",
    available: "Available",
    unavailableNote: "The pump can't be reached over Bluetooth right now. Its schedule keeps running on the pump; the buttons work again once it is back.",
    pump: (n) => `Pump ${n}`,
    unnamed: "Unnamed",
    noSize: "Container size not set",
    lasts: (d) => `lasts ${d} more days`,
    lastsLow: (d) => `lasts ${d} more days – refill soon`,
    off: "Schedule off",
    everyHour: (ml, m) => `${ml} mL every hour at minute ${m}`,
    perDay: (ml) => `${ml} mL/day`,
    doses: (n) => `${n} doses`,
    between: (a, b, n) => `${n} doses between ${a} and ${b}`,
    draft: (type) => `The "${type}" type is not on the pump yet: the pump runs its previous program. Open the settings and fill in what is missing.`,
    doseNow: (ml) => `Dose now · ${ml} mL`,
    refilled: "Refilled",
    refillConfirm: (name) => `Did you refill ${name}? The level resets to the container size.`,
    settings: (n) => `Pump ${n} settings`,
    back: "Back",
    liquid: "Liquid name",
    type: "Schedule type",
    days: "Days",
    doseTime: "Dose time",
    dailyDose: "Daily dose (mL)",
    hourlyMinute: "Minute of each hour",
    time: "Time",
    amount: "Dose (mL)",
    unusedSlot: "0 mL = unused time.",
    total: (ml) => `Daily total: ${ml} mL`,
    start: "Start",
    end: "End",
    count: "Doses",
    containerSize: "Container size (mL)",
    manualDose: "Manual dose (mL)",
    loading: "Loading this type's settings – Home Assistant shows them within about half a minute.",
    liveNote: "While the schedule is on, every change goes to the pump at once.",
    switchLabel: (n, on) => `Pump ${n} schedule ${on ? "on" : "off"}`,
    noDevice: "Choose a Chihiros dosing pump in the card settings.",
    notFound: "This device is not a Chihiros dosing pump, or it has not loaded yet.",
  },
};

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const num = (value) => {
  const n = parseFloat(value);
  return Number.isFinite(n) ? n : null;
};
const fmt = (value, digits = 1) => {
  const n = num(value);
  return n === null ? "–" : String(Math.round(n * 10 ** digits) / 10 ** digits).replace(".", ",");
};
const hhmm = (value) => (value && value.length >= 5 ? value.slice(0, 5) : "");

class ChihirosPumpCard extends HTMLElement {
  static getConfigForm() {
    return {
      schema: [
        { name: "device", required: true, selector: { device: { integration: "chihiros" } } },
        { name: "title", selector: { text: {} } },
      ],
    };
  }

  static getStubConfig() {
    return { device: "" };
  }

  setConfig(config) {
    this._config = { ...config };
    this._layout = undefined;
    this._view = 0;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    if (this._config?.device && this._layout === undefined && !this._loading) this._load();
    this._render();
  }

  getCardSize() {
    return 2 + 3 * (this._layout?.channels.length ?? 2);
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  get _t() {
    const lang = (this._hass?.locale?.language || this._hass?.language || "en").slice(0, 2);
    return TEXT[lang] || TEXT.en;
  }

  async _load() {
    this._loading = true;
    try {
      this._layout = await this._hass.callWS({ type: "chihiros/pump_entities", device_id: this._config.device });
    } catch (err) {
      this._layout = null;
    }
    this._loading = false;
    this._render();
  }

  _state(entityId) {
    return entityId ? this._hass.states[entityId] : undefined;
  }

  _value(entityId) {
    const stateObj = this._state(entityId);
    return stateObj && !["unknown", "unavailable"].includes(stateObj.state) ? stateObj.state : null;
  }

  _label(entityId, option) {
    const stateObj = this._state(entityId);
    if (!stateObj) return option ?? "";
    return this._hass.formatEntityState ? this._hass.formatEntityState(stateObj, option) : option ?? stateObj.state;
  }

  async _call(domain, service, entityId, data = {}) {
    if (!entityId) return;
    try {
      await this._hass.callService(domain, service, { entity_id: entityId, ...data });
    } catch (err) {
      this.dispatchEvent(
        new CustomEvent("hass-notification", { detail: { message: err.message || String(err) }, bubbles: true, composed: true })
      );
      this._render(true);
    }
  }

  _render(force = false) {
    if (!this._hass || !this._config) return;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    // Don't redraw under the cursor while a setting is being typed.
    if (!force && this.shadowRoot.activeElement?.tagName === "INPUT") return;
    const t = this._t;
    let body;
    if (!this._config.device) body = `<p class="note">${esc(t.noDevice)}</p>`;
    else if (this._layout === null) body = `<p class="note">${esc(t.notFound)}</p>`;
    else if (this._layout === undefined) body = "";
    else if (this._view) body = this._settings(this._layout.channels[this._view - 1]);
    else body = this._overview();
    this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card>${body}</ha-card>`;
    this._bind();
  }

  _color(index) {
    return this._config.colors?.[index] || COLORS[index % COLORS.length];
  }

  _overview() {
    const t = this._t;
    const channels = this._layout.channels;
    const available = channels.some((ch) => this._state(ch.entities.dose)?.state !== "unavailable");
    const today = channels.reduce((sum, ch) => sum + (num(this._value(ch.entities.dosed_today)) ?? 0), 0);
    return `
      <header class="head">
        <div>
          <h2>${esc(this._config.title || this._layout.name)}</h2>
          <p class="sub">${esc(t.channels(channels.length))} · ${esc(t.dosedToday(fmt(today)))}</p>
        </div>
        <span class="chip ${available ? "ok" : "off"}"><i></i>${esc(available ? t.available : t.unavailable)}</span>
      </header>
      ${available ? "" : `<p class="note">${esc(t.unavailableNote)}</p>`}
      ${channels.map((ch, i) => this._channel(ch, i)).join("")}`;
  }

  _channel(ch, index) {
    const t = this._t;
    const e = ch.entities;
    const n = ch.channel;
    const size = num(this._value(e.container_size));
    const remaining = num(this._value(e.container_remaining));
    const share = size && remaining !== null ? Math.max(0, Math.min(1, remaining / size)) : null;
    const days = num(this._value(e.days_left));
    let level = t.noSize;
    if (share !== null) {
      const lasts = days === null ? "" : ` · ${(share < LOW ? t.lastsLow : t.lasts)(Math.round(days))}`;
      level = `${fmt(remaining, 0)} / ${fmt(size, 0)} mL${lasts}`;
    }
    const on = this._state(e.schedule)?.state === "on";
    const written = this._state(e.schedule)?.attributes?.schedule_type;
    const chosen = this._value(e.schedule_type);
    const draft = on && written && chosen && written !== chosen ? t.draft(this._label(e.schedule_type, chosen)) : "";
    const ring = share === null ? "#e8ebef" : share < LOW ? "#dc6803" : this._color(index);
    const liquid = this._value(e.liquid) || t.unnamed;
    const doseMl = fmt(this._value(e.dose_volume));
    return `
      <article>
        <div class="row">
          <div class="ring">
            <svg viewBox="0 0 64 64" role="img" aria-label="${esc(level)}">
              <circle cx="32" cy="32" r="26" class="track"></circle>
              <circle cx="32" cy="32" r="26" class="fill" stroke="${ring}"
                stroke-dasharray="${(RING * (share ?? 0)).toFixed(1)} ${RING.toFixed(1)}" transform="rotate(-90 32 32)"></circle>
            </svg>
            <span>${share === null ? "–" : `${Math.round(share * 100)}%`}</span>
          </div>
          <div class="info">
            <div><strong>${esc(liquid)}</strong><small>${esc(t.pump(n))}</small></div>
            <span>${esc(level)}</span>
            <span>${esc(on ? this._plan(e) : t.off)}</span>
          </div>
          <button class="switch ${on ? "on" : ""}" role="switch" aria-checked="${on}" aria-label="${esc(t.switchLabel(n, on))}"
            data-act="toggle" data-ch="${index}"><i></i></button>
        </div>
        ${draft ? `<p class="warn">${esc(draft)}</p>` : ""}
        <div class="actions">
          <button data-act="dose" data-ch="${index}">${esc(t.doseNow(doseMl))}</button>
          <button data-act="refill" data-ch="${index}">${esc(t.refilled)}</button>
          <button class="icon" data-act="open" data-ch="${index}" aria-label="${esc(t.settings(n))}">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12"></path>
            <circle cx="16" cy="6" r="2"></circle><circle cx="10" cy="12" r="2"></circle><circle cx="18" cy="18" r="2"></circle></svg>
          </button>
        </div>
      </article>`;
  }

  _plan(e) {
    const t = this._t;
    const type = this._value(e.schedule_type);
    const parts = [this._label(e.schedule_type, type), this._label(e.days, this._value(e.days)).toLowerCase()];
    const daily = num(this._value(e.daily_dose));
    if (type === "single") parts.push(hhmm(this._value(e.dose_time)), `${fmt(daily)} mL`);
    if (type === "auto") parts.push(t.perDay(fmt(daily)), t.everyHour(fmt((daily ?? 0) / 24, 2), this._value(e.hourly_minute) ?? 0));
    if (type === "timer") {
      for (let slot = 1; slot <= 4; slot++) {
        const ml = num(this._value(e[`timer_${slot}_ml`]));
        if (ml) parts.push(`${hhmm(this._value(e[`timer_${slot}_time`]))} ${fmt(ml)} mL`);
      }
    }
    if (type === "free") {
      for (const w of [1, 2]) {
        const count = num(this._value(e[`window_${w}_count`]));
        if (count) parts.push(t.between(hhmm(this._value(e[`window_${w}_start`])), hhmm(this._value(e[`window_${w}_end`])), count));
      }
      parts.push(t.perDay(fmt(daily)));
    }
    return parts.filter(Boolean).join(" · ");
  }

  _settings(ch) {
    const t = this._t;
    const e = ch.entities;
    const type = this._value(e.schedule_type);
    const typeObj = this._state(e.schedule_type);
    const daysObj = this._state(e.days);
    const liquid = this._value(e.liquid) || t.unnamed;
    const field = (label, part, kind, extra = "") => {
      const value = this._value(e[part]);
      return `<label>${esc(label)}<input type="${kind}" data-part="${part}" data-ch="${ch.channel - 1}"
        value="${esc(kind === "time" ? hhmm(value) : value ?? "")}" ${value === null ? "disabled" : ""} ${extra}></label>`;
    };
    const fields = {
      single: () => `<div class="grid2">${field(t.doseTime, "dose_time", "time")}${field(t.dailyDose, "daily_dose", "number", 'step="0.1"')}</div>`,
      auto: () => `<div class="grid2">${field(t.dailyDose, "daily_dose", "number", 'step="0.1"')}${field(t.hourlyMinute, "hourly_minute", "number", 'min="0" max="59"')}</div>`,
      timer: () => {
        const total = [1, 2, 3, 4].reduce((sum, s) => sum + (num(this._value(e[`timer_${s}_ml`])) ?? 0), 0);
        const rows = [1, 2, 3, 4]
          .map((s) => `<div class="slot"><b>${s}</b>${field(t.time, `timer_${s}_time`, "time")}${field(t.amount, `timer_${s}_ml`, "number", 'step="0.1" min="0"')}</div>`)
          .join("");
        return `${rows}<p class="hint">${esc(t.unusedSlot)} ${esc(t.total(fmt(total)))}</p>`;
      },
      free: () =>
        field(t.dailyDose, "daily_dose", "number", 'step="0.1"') +
        [1, 2]
          .map((w) => `<div class="grid3">${field(t.start, `window_${w}_start`, "time")}${field(t.end, `window_${w}_end`, "time")}${field(t.count, `window_${w}_count`, "number", 'min="0" max="24"')}</div>`)
          .join(""),
    };
    const typeFields = fields[type] ? fields[type]() : "";
    const loading = typeFields.includes("disabled") ? `<p class="hint">${esc(t.loading)}</p>` : "";
    const options = (stateObj, part) =>
      (stateObj?.attributes?.options || [])
        .map((option) => `<button class="opt ${stateObj.state === option ? "sel" : ""}" aria-pressed="${stateObj.state === option}"
          data-act="option" data-part="${part}" data-option="${esc(option)}" data-ch="${ch.channel - 1}">${esc(this._label(e[part], option))}</button>`)
        .join("");
    return `
      <header class="head">
        <button class="icon" data-act="back" aria-label="${esc(t.back)}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 18l-6-6 6-6"></path></svg></button>
        <div class="grow"><h2>${esc(liquid)} · ${esc(t.pump(ch.channel))}</h2><p class="sub">${esc(t.liveNote)}</p></div>
      </header>
      ${field(t.liquid, "liquid", "text")}
      <fieldset><legend>${esc(t.type)}</legend><div class="seg">${options(typeObj, "schedule_type")}</div></fieldset>
      <fieldset><legend>${esc(t.days)}</legend><div class="chips">${options(daysObj, "days")}</div></fieldset>
      ${typeFields}${loading}
      <div class="grid2">${field(t.containerSize, "container_size", "number", 'min="0"')}${field(t.manualDose, "dose_volume", "number", 'step="0.1"')}</div>`;
  }

  _bind() {
    const root = this.shadowRoot;
    root.querySelectorAll("button[data-act]").forEach((button) => button.addEventListener("click", () => this._act(button)));
    root.querySelectorAll("input[data-part]").forEach((input) => input.addEventListener("change", () => this._set(input)));
  }

  _act(button) {
    const ch = this._layout?.channels[Number(button.dataset.ch)];
    const e = ch?.entities;
    switch (button.dataset.act) {
      case "toggle":
        this._call("switch", this._state(e.schedule)?.state === "on" ? "turn_off" : "turn_on", e.schedule);
        break;
      case "dose":
        this._call("button", "press", e.dose);
        break;
      case "refill":
        if (window.confirm(this._t.refillConfirm(this._value(e.liquid) || this._t.pump(ch.channel)))) {
          this._call("button", "press", e.container_refilled);
        }
        break;
      case "open":
        this._view = ch.channel;
        this._render(true);
        break;
      case "back":
        this._view = 0;
        this._render(true);
        break;
      case "option":
        this._call("select", "select_option", e[button.dataset.part], { option: button.dataset.option });
        break;
    }
  }

  _set(input) {
    const e = this._layout.channels[Number(input.dataset.ch)].entities;
    const entityId = e[input.dataset.part];
    if (input.type === "time") this._call("time", "set_value", entityId, { time: `${input.value}:00` });
    else if (input.type === "number") this._call("number", "set_value", entityId, { value: Number(input.value) });
    else this._call("text", "set_value", entityId, { value: input.value });
    input.blur();
  }
}

const STYLE = `
  ha-card { padding: 16px; display: flex; flex-direction: column; gap: 14px; }
  h2 { margin: 0; font-size: 18px; font-weight: 600; }
  .head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  .grow { flex: 1; min-width: 0; }
  .sub, .hint { margin: 2px 0 0; font-size: 13px; color: var(--secondary-text-color); }
  .note { margin: 0; font-size: 13px; line-height: 1.4; padding: 8px 10px; border-radius: 10px;
    background: var(--secondary-background-color); }
  .warn { margin: 0; font-size: 13px; line-height: 1.4; padding: 8px 10px; border-radius: 10px;
    background: rgba(245, 158, 11, 0.18); color: var(--primary-text-color); border-left: 0; }
  .chip { display: flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 600; padding: 4px 10px;
    border-radius: 999px; white-space: nowrap; }
  .chip i { width: 8px; height: 8px; border-radius: 50%; }
  .chip.ok { background: rgba(22, 163, 74, 0.15); } .chip.ok i { background: #16a34a; }
  .chip.off { background: var(--secondary-background-color); } .chip.off i { background: #64748b; }
  article { border: 1px solid var(--divider-color); border-radius: 14px; padding: 12px; display: flex;
    flex-direction: column; gap: 10px; }
  .row { display: flex; align-items: center; gap: 14px; }
  .ring { position: relative; width: 64px; height: 64px; flex: none; }
  .ring svg { width: 64px; height: 64px; }
  .ring circle { fill: none; stroke-width: 7; }
  .ring .track { stroke: var(--divider-color); }
  .ring .fill { stroke-linecap: round; }
  .ring span { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
    font-size: 14px; font-weight: 700; }
  .info { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; font-size: 13px;
    color: var(--secondary-text-color); }
  .info strong { font-size: 16px; color: var(--primary-text-color); margin-right: 8px; }
  .info small { font-size: 12px; }
  button { font: inherit; color: var(--primary-text-color); cursor: pointer; }
  .switch { flex: none; width: 46px; height: 28px; border: none; border-radius: 999px; padding: 3px;
    background: var(--disabled-color, #c3cad3); display: flex; justify-content: flex-start; }
  .switch.on { background: var(--primary-color); justify-content: flex-end; }
  .switch i { width: 22px; height: 22px; border-radius: 50%; background: #fff; box-shadow: 0 1px 2px rgba(0,0,0,.25); }
  .actions { display: flex; gap: 8px; }
  .actions button, .icon { min-height: 44px; border: 1px solid var(--divider-color); border-radius: 10px;
    background: var(--card-background-color); font-size: 13px; font-weight: 600; }
  .actions button { flex: 1; padding: 0 6px; white-space: nowrap; font-size: 12.5px; }
  .actions button:first-child { flex: 1.5; }
  .icon { flex: none; width: 44px; display: flex; align-items: center; justify-content: center; }
  .icon svg { width: 18px; height: 18px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round;
    stroke-linejoin: round; }
  fieldset { border: none; margin: 0; padding: 0; }
  legend, label { font-size: 13px; font-weight: 600; color: var(--secondary-text-color); }
  legend { padding: 0; margin-bottom: 8px; }
  label { display: flex; flex-direction: column; gap: 6px; min-width: 0; }
  input { min-height: 44px; box-sizing: border-box; width: 100%; border: 1px solid var(--divider-color);
    border-radius: 10px; padding: 0 10px; font: inherit; font-size: 15px; color: var(--primary-text-color);
    background: var(--card-background-color); }
  input:disabled { opacity: .5; }
  .seg { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 4px; padding: 4px;
    border-radius: 12px; background: var(--secondary-background-color); }
  .seg .opt { min-height: 40px; border: none; border-radius: 9px; background: transparent; font-size: 13px;
    font-weight: 600; }
  .seg .opt.sel { background: var(--card-background-color); color: var(--primary-color);
    box-shadow: 0 1px 2px rgba(0,0,0,.15); }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; }
  .chips .opt { min-height: 36px; padding: 0 12px; border-radius: 999px; border: 1px solid var(--divider-color);
    background: var(--card-background-color); font-size: 13px; }
  .chips .opt.sel { border-color: var(--primary-color); color: var(--primary-color); font-weight: 600; }
  .grid2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
  .grid3 { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) 80px; gap: 8px; }
  .slot { display: grid; grid-template-columns: 20px minmax(0, 1fr) minmax(0, 1fr); gap: 8px; align-items: end; }
  .slot b { padding-bottom: 12px; }
`;

if (!customElements.get("chihiros-pump-card")) {
  customElements.define("chihiros-pump-card", ChihirosPumpCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "chihiros-pump-card",
    name: "Chihiros dosing pump",
    description: "Container levels, schedules and settings of every channel of a Chihiros dosing pump.",
    documentationURL: "https://github.com/TheMicDiet/chihiros-led-control",
  });
}
