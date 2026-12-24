// Native links and forms still work without these shortcuts.
const words = document.getElementById("words");
const mode = document.querySelector("select[name=kind]");
const listener = document.querySelector("#recipient select");
const voice = document.querySelector("#voice select");

if (words && mode) {
  function sync() {
    const chosen = mode.selectedOptions[0];
    words.placeholder = chosen.dataset.hint;
    document.getElementById("hint").textContent = chosen.dataset.tip;
    if (voice) {
      voice.disabled = mode.value !== "say";
      document.getElementById("voice").hidden = voice.disabled;
      if (voice.disabled) voice.value = "private";
    }
    if (listener) {
      listener.disabled = !["action", "say"].includes(mode.value);
      document.getElementById("recipient").hidden = listener.disabled;
    }
  }
  mode.addEventListener("change", sync);
  sync();
  document.querySelectorAll("[data-act], [data-person]").forEach((button) => {
    button.addEventListener("click", () => {
      if (button.dataset.person) {
        mode.value = "say";
        listener.value = button.dataset.person;
      } else {
        mode.value = button.dataset.mode ?? "action";
        words.value = button.dataset.act;
        if (listener) listener.value = "";
      }
      sync();
      words.focus();
    });
  });
  words.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      words.form.requestSubmit();
    }
  });
}

let working = false;
document.addEventListener("submit", (event) => {
  if (working) {
    event.preventDefault();
    return;
  }
  working = true;
  document.getElementById("working").hidden = false;
  event.target.setAttribute("aria-busy", "true");
  event.target.querySelector("button")?.setAttribute("aria-disabled", "true");
});
window.addEventListener("pageshow", () => {
  working = false;
  document.getElementById("working").hidden = true;
  document
    .querySelectorAll("[aria-busy]")
    .forEach((el) => el.removeAttribute("aria-busy"));
  document
    .querySelectorAll("button[aria-disabled]")
    .forEach((el) => el.removeAttribute("aria-disabled"));
});
