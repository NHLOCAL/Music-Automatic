const preview = document.querySelector("dialog");
document.querySelector(".screen").addEventListener("click", (event) => {
  if (!preview.showModal || event.ctrlKey || event.metaKey || event.shiftKey)
    return;
  event.preventDefault();
  preview.showModal();
  preview.scrollLeft = (preview.clientWidth - preview.scrollWidth) / 2;
});
preview.addEventListener("click", (event) => {
  if (event.target === preview) preview.close();
});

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

const slides = [
  ["setup", "בחירת תיקיות", "בחירת תיקיית המוזיקה ותיקיית הגיבוי"],
  ["scanning", "סריקה", "התקדמות הסריקה והשוואת התיקיות"],
  ["summary", "סיכום", "סיכום הסריקה עם שלוש קבוצות בטוחות ואחת לבדיקה"],
  ["review", "השוואה", "השוואת שני עותקים של צלילי שבת עם 12 ו-13 שירים"],
  ["finalize", "אישור", "בדיקת שלוש התיקיות המיועדות להעברה לסל המחזור"],
];
const screenLink = document.querySelector(".screen");
const panels = document.querySelectorAll(".controls");
let current = 0;
function selectSlide(index) {
  current = Math.max(0, Math.min(index, slides.length - 1));
  const [file, title, description] = slides[current];
  screenLink.href = "assets/" + file + ".webp";
  screenLink.setAttribute("aria-label", "הגדלת הדוגמה: " + description);
  for (const img of document.querySelectorAll(".screen img,dialog img")) {
    img.src = screenLink.href;
    img.alt = description;
  }
  for (const panel of panels) {
    const [back, label, next] = panel.children;
    back.disabled = current === 0;
    label.textContent =
      title + " (" + (current + 1) + "/" + slides.length + ")";
    next.querySelector("b").textContent =
      current === slides.length - 1 ? "להתחלה" : "הבא";
  }
}
for (const panel of panels) {
  panel.innerHTML =
    '<button type="button" aria-label="השלב הקודם"><svg aria-hidden="true"><use href="assets/lucide.svg#arrow-right"/></svg>הקודם</button><span aria-live="polite" aria-atomic="true"></span><button type="button"><b>הבא</b><svg aria-hidden="true"><use href="assets/lucide.svg#arrow-left"/></svg></button>';
  const [back, , next] = panel.children;
  back.onclick = () => {
    if (current === 1) next.focus({ preventScroll: true });
    selectSlide(current - 1);
  };
  next.onclick = () => selectSlide((current + 1) % slides.length);
  panel.hidden = false;
  panel.parentElement.addEventListener("keydown", (event) => {
    if (
      event.altKey ||
      event.ctrlKey ||
      event.metaKey ||
      !["ArrowLeft", "ArrowRight"].includes(event.key)
    )
      return;
    event.preventDefault();
    if (
      event.key === "ArrowRight" &&
      current === 1 &&
      document.activeElement === back
    )
      next.focus({ preventScroll: true });
    selectSlide(current + (event.key === "ArrowLeft" ? 1 : -1));
  });
}
selectSlide(0);
