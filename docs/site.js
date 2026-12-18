// Keep the verified direct URL in HTML for filtered networks and offline API responses.
async function updateInstaller() {
  const repo = "NHLOCAL/Music-Automatic";
  const response = await fetch(
    "https://api.github.com/repos/" + repo + "/releases/latest",
  );
  if (!response.ok) return;
  const release = await response.json();
  const installer = release.assets.find((asset) =>
    /^Music-Automatic-\d+\.\d+\.\d+-setup-x64\.exe$/.test(asset.name),
  );
  if (
    !installer ||
    !installer.browser_download_url.startsWith(
      "https://github.com/" + repo + "/releases/download/",
    )
  )
    return;
  const version = installer.name.split("-")[2];
  document
    .querySelectorAll(".download")
    .forEach((link) => (link.href = installer.browser_download_url));
  document
    .querySelectorAll(".version")
    .forEach((label) => (label.textContent = version));
}
updateInstaller().catch(() => {
  /* The embedded installer remains available. */
});

const tour = document.querySelector(".tour");
const slot = tour.parentElement;
const dialog = document.querySelector("dialog");
const viewport = tour.querySelector(".viewport");
const scene = tour.querySelector(".scene");
const still = tour.querySelector(".still");
const img = still.querySelector("img");
const targets = tour.querySelector(".targets");
const zoom = tour.querySelector(".zoom");
const prev = tour.querySelector(".prev");
const next = tour.querySelector(".next");
const steps = tour.querySelector(".steps");
const statusText = tour.querySelector(".announcement");
const slides = [
  ["setup", "תיקיות", "בחירת תיקיית המוזיקה ותיקיית הגיבוי"],
  ["scanning", "סריקה", "התקדמות הסריקה והשוואת התיקיות"],
  ["summary", "סיכום", "נמצאו שלוש קבוצות בטוחות ואחת לבדיקה"],
  ["review", "השוואה", "השוואת שני עותקים של צלילי שבת עם 12 ו-13 שירים"],
  ["finalize", "אישור", "בדיקת התיקיות לפני ההעברה לסל המחזור"],
];
let current = 0,
  keeper = 0,
  timer;
function button(label, action) {
  const el = document.createElement("button");
  el.type = "button";
  el.setAttribute("aria-label", label);
  el.title = label;
  el.onclick = action;
  return el;
}
const tabs = slides.map(([, name], index) => {
  const tab = button(name, () => show(index));
  tab.textContent = name;
  steps.append(tab);
  return tab;
});
// Bounds are expressed in the 1160 x 760 logical pixels used to capture the app.
function hotspot([x, y, w, h], label, action, style = "") {
  const el = button(label, action);
  Object.assign(el.style, {
    left: (x / 1160) * 100 + "%",
    top: (y / 760) * 100 + "%",
    width: (w / 1160) * 100 + "%",
    height: (h / 760) * 100 + "%",
  });
  el.className = style;
  targets.append(el);
}
function choose(copy) {
  keeper = copy;
  show(4);
}
function done() {
  const message = document.createElement("div");
  message.className = "message";
  const title = document.createElement("strong");
  title.textContent = "ההדגמה הסתיימה. לא בוצעו שינויים בקבצים.";
  const restart = button("התחלה מחדש", () => show(0));
  restart.textContent = "התחלה מחדש";
  message.append(title, restart);
  targets.replaceChildren(message);
  viewport.scrollLeft = (scene.offsetWidth - viewport.clientWidth) / 2;
  viewport.scrollTop = (scene.offsetHeight - viewport.clientHeight) / 2;
  restart.focus({ preventScroll: true });
}
function focusArea() {
  if (!dialog.open) return;
  if (targets.querySelector(".message")) {
    viewport.scrollLeft = (scene.offsetWidth - viewport.clientWidth) / 2;
    viewport.scrollTop = (scene.offsetHeight - viewport.clientHeight) / 2;
    return;
  }
  const [x, y] = [
    [0.5, 0.83],
    [0.5, 0.5],
    [0.5, 0.68],
    [0.38, 0.88],
    [0.12, 0.08],
  ][current];
  viewport.scrollLeft = x * scene.offsetWidth - viewport.clientWidth / 2;
  viewport.scrollTop = y * scene.offsetHeight - viewport.clientHeight / 2;
}
function show(index) {
  clearTimeout(timer);
  const focusLost = targets.contains(document.activeElement);
  current = index;
  tour.dataset.slide = slides[index][0];
  if (!current) keeper = 0;
  const [file, title, description] = slides[index];
  const url =
    "assets/" + (index === 4 && keeper ? "keep" + keeper : file) + ".webp?v=4";
  const decision =
    index === 4
      ? keeper
        ? "נבחר עותק " + keeper + " לשמירה"
        : "שני העותקים של צלילי שבת נשמרים"
      : "";
  img.alt = description + " " + decision;
  img.src = still.href = url;
  tabs.forEach((tab, i) => {
    if (i === index) tab.setAttribute("aria-current", "step");
    else tab.removeAttribute("aria-current");
  });
  if (!index && document.activeElement === prev)
    next.focus({ preventScroll: true });
  prev.disabled = index === 0;
  next.querySelector("span").textContent = index === 4 ? "להתחלה" : "הבא";
  statusText.textContent =
    "שלב " + (index + 1) + " מתוך 5. " + title + ". " + decision;
  targets.replaceChildren();
  if (index === 0) {
    hotspot(
      [322, 622, 132, 38],
      "התחל סריקה לדוגמה",
      () => {
        show(1);
        timer = setTimeout(() => show(2), 2300);
      },
      "primary",
    );
  } else if (index === 1) {
    hotspot([226, 220, 708, 325], "הצגת סיכום הסריקה", () => show(2));
  } else if (index === 2) {
    hotspot([256, 494, 648, 48], "פתח סביבת עבודה", () => show(3), "primary");
  } else if (index === 3) {
    hotspot([458, 703, 398, 38], "שמירת עותק 1", () => choose(1), "primary");
    hotspot([24, 703, 398, 38], "שמירת עותק 2", () => choose(2), "primary");
    hotspot([817, 147, 50, 45], "בחירת עותק 1", () => choose(1));
    hotspot([384, 147, 49, 45], "בחירת עותק 2", () => choose(2));
    hotspot([15, 74, 258, 38], "שמירת כל העותקים", () => choose(0));
    hotspot([160, 24, 160, 29], "עבור לשלב ההעברה", () => show(4));
    hotspot([14, 24, 141, 29], "הצגת רשימת ההעברה", () => show(4));
  } else {
    hotspot([41, 39, 180, 36], "סיום ההדגמה ללא מחיקה", done, "finish");
    if (keeper)
      hotspot([950, 230, 178, 28], "ביטול ההעברה של צלילי שבת", () =>
        choose(0),
      );
  }
  if (focusLost) tabs[index].focus({ preventScroll: true });
  focusArea();
}
function updateZoom() {
  const label = dialog.open ? "סגירת ההגדלה" : "הגדלת ההדגמה";
  for (const el of [zoom, still]) el.setAttribute("aria-label", label);
  zoom.title = label;
  zoom
    .querySelector("use")
    .setAttribute(
      "href",
      "assets/lucide.svg#" + (dialog.open ? "x" : "expand"),
    );
}
function toggleZoom() {
  if (dialog.open) {
    dialog.close();
    return;
  }
  slot.style.height = tour.offsetHeight + "px";
  dialog.append(tour);
  dialog.showModal();
  updateZoom();
  zoom.focus({ preventScroll: true });
  focusArea();
}
dialog.onclose = () => {
  slot.append(tour);
  slot.style.height = "";
  updateZoom();
  zoom.focus({ preventScroll: true });
};
dialog.onclick = (e) => {
  if (e.target === dialog) dialog.close();
};
zoom.onclick = toggleZoom;
still.onclick = (e) => {
  if (e.ctrlKey || e.metaKey || e.shiftKey) return;
  e.preventDefault();
  toggleZoom();
};
prev.onclick = () => show(current - 1);
next.onclick = () => show((current + 1) % slides.length);
tour.onkeydown = (e) => {
  if (e.altKey || e.ctrlKey || e.metaKey) return;
  if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
    e.preventDefault();
    show(Math.min(4, Math.max(0, current + (e.key === "ArrowLeft" ? 1 : -1))));
    if (steps.contains(document.activeElement))
      tabs[current].focus({ preventScroll: true });
  }
};
window.addEventListener("resize", focusArea);
steps.hidden = tour.querySelector(".tools").hidden = false;
show(0);
updateZoom();
