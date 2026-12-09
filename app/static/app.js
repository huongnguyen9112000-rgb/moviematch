(() => {
  "use strict";

  // ---------- luu tru tren trinh duyet (co the bi chan -> van chay) ----------
  const store = {
    get(key, fallback) {
      try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
    },
    set(key, value) {
      try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* bo qua */ }
    },
  };
  const FAV = "mm_fav", PICKS = "mm_picks";
  // Da dang nhap: yeu thich luu tren may chu. Chua dang nhap: luu tren trinh duyet.
  const loggedIn = Boolean(document.body.dataset.user);
  let memFav = null;
  const getFavs = () => (memFav ??= loggedIn ? [] : store.get(FAV, []).filter(Number.isInteger));
  const saveFavs = (ids) => { memFav = ids; if (!loggedIn) store.set(FAV, ids); };
  const send = (url, method, body) => fetch(url, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  }).catch(() => {});

  async function syncFavs() {
    if (!loggedIn) return;
    try {
      const local = store.get(FAV, []).filter(Number.isInteger);
      if (local.length) {  // gop yeu thich tao luc chua dang nhap vao tai khoan
        await send("/api/favorites/merge", "POST", { ids: local });
        store.set(FAV, []);
      }
      const res = await fetch("/api/favorites");
      if (res.ok) memFav = (await res.json()).ids;
    } catch { /* giu danh sach rong */ }
  }

  // ---------- yeu thich ----------
  function paintFavs() {
    const favs = getFavs();
    document.querySelectorAll(".fav").forEach((btn) => {
      const on = favs.includes(Number(btn.dataset.id));
      btn.classList.toggle("on", on);
      btn.setAttribute("aria-pressed", on);
      btn.textContent = (on ? "♥" : "♡") + (btn.dataset.label ? (on ? " Đã yêu thích" : " Yêu thích") : "");
    });
    const badge = document.getElementById("fav-count");
    if (badge) { badge.textContent = favs.length; badge.hidden = favs.length === 0; }
  }

  document.addEventListener("click", (event) => {
    const btn = event.target.closest(".fav");
    if (!btn) return;
    event.preventDefault();
    const id = Number(btn.dataset.id);
    const favs = getFavs();
    const adding = !favs.includes(id);
    saveFavs(adding ? [id, ...favs] : favs.filter((x) => x !== id));
    if (loggedIn) send(`/api/favorites/${id}`, adding ? "PUT" : "DELETE");
    paintFavs();
    if (document.getElementById("fav-page") && !getFavs().includes(id)) renderFavPage();
  });

  // ---------- trang yeu thich ----------
  async function renderFavPage() {
    const grid = document.getElementById("fav-grid");
    if (!grid) return;
    const ids = getFavs();
    document.getElementById("fav-empty").hidden = ids.length > 0;
    document.getElementById("fav-actions").hidden = ids.length === 0;
    document.getElementById("fav-recommend").href = "/for-you?ids=" + ids.slice(0, 15).join(",");
    if (!ids.length) { grid.innerHTML = ""; return; }
    try {
      const res = await fetch("/partial/cards?ids=" + ids.slice(0, 100).join(","));
      grid.innerHTML = await res.text();
      paintFavs();
    } catch { grid.textContent = "Không tải được danh sách. Thử tải lại trang."; }
  }
  document.getElementById("fav-clear")?.addEventListener("click", () => {
    if (!confirm("Xóa toàn bộ danh sách yêu thích?")) return;
    if (loggedIn) getFavs().forEach((id) => send(`/api/favorites/${id}`, "DELETE"));
    saveFavs([]); paintFavs(); renderFavPage();
  });

  // ---------- xem them ----------
  const more = document.getElementById("more");
  if (more) {
    let page = Number(more.dataset.page);
    const total = Number(more.dataset.total);
    more.addEventListener("click", async (event) => {
      event.preventDefault();
      more.textContent = "Đang tải...";
      try {
        const res = await fetch(`/?${more.dataset.query}&page=${page + 1}&partial=1`);
        if (!res.ok) throw new Error();
        document.getElementById("grid").insertAdjacentHTML("beforeend", await res.text());
        page += 1;
        paintFavs();
        if (page * 24 >= total) more.parentNode.remove();
        else { more.textContent = "Xem thêm"; more.href = `/?${more.dataset.query}&page=${page + 1}`; }
      } catch { more.textContent = "Lỗi, bấm để thử lại"; }
    });
  }

  // ---------- goi y khi go ----------
  function attachSuggest(input, onPick) {
    const box = document.createElement("ul");
    box.className = "suggest";
    box.hidden = true;
    input.parentNode.style.position = "relative";
    input.parentNode.appendChild(box);
    let timer = 0, seq = 0;

    const close = () => { box.hidden = true; box.innerHTML = ""; };
    async function search() {
      const q = input.value.trim();
      if (q.length < 2) return close();
      const mine = ++seq;
      try {
        const res = await fetch("/api/suggest?q=" + encodeURIComponent(q));
        if (!res.ok || mine !== seq) return;
        const items = await res.json();
        box.innerHTML = "";
        items.forEach((item) => {
          const li = document.createElement("li");
          const a = document.createElement("a");
          a.href = "/recommendations/" + item.id;
          if (item.poster) {
            const img = document.createElement("img");
            img.src = item.poster; img.alt = ""; img.loading = "lazy";
            a.appendChild(img);
          }
          const text = document.createElement("span");
          text.textContent = item.name + (item.year ? ` (${item.year})` : "");
          a.appendChild(text);
          a.addEventListener("click", (e) => {
            if (!onPick) return;
            e.preventDefault();
            onPick(item);
            input.value = "";
            close();
          });
          li.appendChild(a);
          box.appendChild(li);
        });
        box.hidden = items.length === 0;
      } catch { close(); }
    }
    input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(search, 220); });
    input.addEventListener("keydown", (e) => { if (e.key === "Escape") close(); });
    document.addEventListener("click", (e) => { if (!input.parentNode.contains(e.target)) close(); });
  }

  // ---------- chon nhieu phim de nhan goi y ----------
  const picker = document.getElementById("picker");
  const pickInput = document.getElementById("pick-input");
  let picks = [];
  const savePicks = () => store.set(PICKS, picks);

  function addPick(item) {
    if (picks.length >= 15 || picks.some((p) => p.id === item.id)) return;
    picks.push({ id: item.id, name: item.name, year: item.year, poster: item.poster });
    savePicks();
    renderPicks();
  }

  function renderPicks() {
    const list = document.getElementById("picked-list");
    if (!list) return;
    list.innerHTML = "";
    picks.forEach((p) => {
      const chip = document.createElement("span");
      chip.className = "chip-pick";
      if (p.poster) {
        const img = document.createElement("img");
        img.src = p.poster; img.alt = "";
        chip.appendChild(img);
      }
      const label = document.createElement("span");
      label.textContent = p.name + (p.year ? ` (${p.year})` : "");
      const remove = document.createElement("button");
      remove.type = "button";
      remove.setAttribute("aria-label", "Bỏ " + p.name);
      remove.textContent = "×";
      remove.addEventListener("click", () => {
        picks = picks.filter((x) => x.id !== p.id);
        savePicks();
        renderPicks();
      });
      chip.append(label, remove);
      list.appendChild(chip);
    });
    document.getElementById("pick-go").disabled = picks.length === 0;
  }

  if (picker) {
    let initial = [];
    try { initial = JSON.parse(picker.dataset.initial || "[]"); } catch { /* bo qua */ }
    picks = picker.dataset.fromUrl ? initial : store.get(PICKS, []);
    if (picker.dataset.fromUrl) savePicks();
    renderPicks();
    attachSuggest(pickInput, addPick);
    document.getElementById("pick-go").addEventListener("click", () => {
      location.href = "/for-you?ids=" + picks.map((p) => p.id).join(",");
    });
    document.getElementById("pick-clear").addEventListener("click", () => {
      picks = []; savePicks(); renderPicks();
    });
    document.getElementById("pick-from-fav").addEventListener("click", async () => {
      const ids = getFavs().slice(0, 15);
      if (!ids.length) { alert("Bạn chưa có phim yêu thích nào."); return; }
      try {
        const res = await fetch("/api/movies/by-ids?ids=" + ids.join(","));
        (await res.json()).forEach(addPick);
      } catch { alert("Không tải được danh sách yêu thích."); }
    });
  }

  document.getElementById("pick-add")?.addEventListener("click", (event) => {
    const btn = event.currentTarget;
    let item;
    try { item = JSON.parse(btn.dataset.pick); } catch { return; }
    picks = store.get(PICKS, []);
    if (!picks.some((p) => p.id === item.id) && picks.length < 15) {
      picks.push(item);
      savePicks();
    }
    btn.textContent = `✓ Đã thêm (${picks.length}) · Xem gợi ý`;
    btn.onclick = () => { location.href = "/for-you?ids=" + picks.map((p) => p.id).join(","); };
  });

  // ---------- trailer ----------
  document.getElementById("trailer-btn")?.addEventListener("click", (event) => {
    const box = document.getElementById("trailer");
    const key = event.currentTarget.dataset.key;
    if (!box.hidden) { box.hidden = true; box.innerHTML = ""; return; }
    const frame = document.createElement("iframe");
    frame.src = `https://www.youtube-nocookie.com/embed/${encodeURIComponent(key)}?autoplay=1&rel=0`;
    frame.allow = "autoplay; encrypted-media; picture-in-picture";
    frame.allowFullscreen = true;
    frame.title = "Trailer";
    box.appendChild(frame);
    box.hidden = false;
    box.scrollIntoView({ behavior: "smooth", block: "center" });
  });

  // dong menu tha xuong khi bam ra ngoai
  document.addEventListener("click", (event) => {
    document.querySelectorAll("details.menu[open], details.user-menu[open], details.genre-pick[open]")
      .forEach((d) => { if (!d.contains(event.target)) d.removeAttribute("open"); });
  });

  // ---------- khoi dong ----------
  const search = document.querySelector('input[data-suggest="nav"]');
  if (search) attachSuggest(search, null);
  paintFavs();
  syncFavs().then(() => { paintFavs(); renderFavPage(); });
})();
