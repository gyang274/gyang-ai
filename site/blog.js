// gyang.ai/blog：目录收起 / 抽屉、语言切换、阅读进度、当前小节高亮。没有脚本时正文和目录照样能用。
const root = document.documentElement;
const narrow = matchMedia("(max-width: 960px)");
const btn = document.querySelector(".toggle");
const scrim = document.querySelector(".scrim");

const isOpen = () => (narrow.matches ? root.classList.contains("toc-on") : !root.classList.contains("toc-off"));
function sync() {
  const open = isOpen();
  btn.setAttribute("aria-expanded", String(open));
  const label = open ? btn.dataset.fold : btn.dataset.open;
  btn.title = label;
  btn.querySelector(".vh").textContent = label;
  scrim.hidden = !(narrow.matches && open);
}
function setOpen(open) {
  if (narrow.matches) root.classList.toggle("toc-on", open);
  else {
    root.classList.toggle("toc-off", !open);
    try { localStorage.setItem("toc", open ? "1" : "0"); } catch (e) {}
  }
  sync();
}
btn.addEventListener("click", () => setOpen(!isOpen()));
scrim.addEventListener("click", () => setOpen(false));
addEventListener("keydown", (e) => e.key === "Escape" && narrow.matches && isOpen() && (setOpen(false), btn.focus()));
document.querySelector(".side").addEventListener("click", (e) => e.target.closest("a") && narrow.matches && setOpen(false));
narrow.addEventListener("change", () => { root.classList.remove("toc-on"); sync(); });
sync();

// 语言：记住选择；对应版本不存在时，按钮不可用，并在页首说明
const alts = JSON.parse(document.querySelector("script[data-alts]").dataset.alts);
const lang = document.querySelector(".lang");
lang.addEventListener("click", () => {
  const to = lang.dataset.lang;
  try { localStorage.setItem("lang", to); } catch (e) {}
  if (alts[to]) location.href = alts[to] + location.hash;
  else root.dataset.pref = to, notice();
});
function notice() {
  const only = document.querySelector(".only");
  only.hidden = !(only.textContent.trim() && root.dataset.pref === lang.dataset.lang);
}
notice();

// 阅读进度
const bar = document.querySelector(".progress i");
const onScroll = () => {
  const p = root.scrollTop / Math.max(1, root.scrollHeight - root.clientHeight);
  bar.style.width = `${(p * 100).toFixed(1)}%`;
};
addEventListener("scroll", onScroll, { passive: true });
onScroll();

// 当前小节：顶部已越过的最后一节，在目录里亮起
const links = [...document.querySelectorAll(".post.cur ol a")].map((a) => [document.getElementById(a.hash.slice(1)), a]);
if (links.length) {
  let last = null;
  const spy = () => {
    let cur = links[0];
    for (const l of links) if (l[0].getBoundingClientRect().top < 120) cur = l;
    if (root.scrollTop + root.clientHeight >= root.scrollHeight - 2) cur = links[links.length - 1];
    if (cur !== last) { last?.[1].classList.remove("on"); cur[1].classList.add("on"); last = cur; }
  };
  addEventListener("scroll", spy, { passive: true });
  spy();
}
