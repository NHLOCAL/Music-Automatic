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
