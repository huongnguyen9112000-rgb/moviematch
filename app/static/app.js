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
  const send = (url, method, body) => fetch(url, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const quiet = (promise) => promise.catch(() => {});

  // ---------- 3 danh sach: Yeu thich, Xem sau, Da xem ----------
  // Da dang nhap: luu tren may chu. Chua dang nhap: luu tren trinh duyet.
  const loggedIn = Boolean(document.body.dataset.user);
  const NAMES = ["fav", "later", "watched"];
  const KEY = { fav: "mm_fav", later: "mm_later", watched: "mm_watched" };
  const LABEL = {
    fav: ["♡ Yêu thích", "♥ Đã yêu thích"],
    later: ["＋ Xem sau", "✓ Trong Xem sau"],
    watched: ["Đánh dấu đã xem", "✓ Đã xem"],
  };
  const TITLE = {
    fav: ["Yêu thích", "Bỏ yêu thích"],
    later: ["Thêm vào Xem sau", "Bỏ khỏi Xem sau"],
    watched: ["Đánh dấu đã xem", "Bỏ đánh dấu đã xem"],
  };
  const readLocal = (name) => store.get(KEY[name], []).filter(Number.isInteger);
  const lists = {};
  NAMES.forEach((name) => { lists[name] = loggedIn ? [] : readLocal(name); });
  const has = (name, id) => lists[name].includes(id);

  function setList(name, ids) {
    lists[name] = ids;
    if (!loggedIn) store.set(KEY[name], ids);
  }

  function toggle(name, id) {
    const adding = !has(name, id);
    setList(name, adding ? [id, ...lists[name]] : lists[name].filter((x) => x !== id));
    if (adding && name === "watched" && has("later", id)) {  // xem roi thi bo khoi "Xem sau"
      setList("later", lists.later.filter((x) => x !== id));
    }
    if (loggedIn) quiet(send(`/api/lists/${name}/${id}`, adding ? "PUT" : "DELETE"));
    return adding;
  }

  async function syncLists() {
    if (!loggedIn) return;
    try {
      const local = {};
      NAMES.forEach((name) => { const ids = readLocal(name); if (ids.length) local[name] = ids; });
      if (Object.keys(local).length) {  // gop danh sach tao luc chua dang nhap vao tai khoan
        const res = await send("/api/lists/merge", "POST", local);
        if (res.ok) NAMES.forEach((name) => store.set(KEY[name], []));
      }
      const res = await fetch("/api/lists");
      if (res.ok) {
        const data = await res.json();
        NAMES.forEach((name) => { lists[name] = (data[name] || []).filter(Number.isInteger); });
      }
    } catch { /* giu danh sach rong */ }
  }

  function paint() {
    document.querySelectorAll(".mark[data-list]").forEach((btn) => {
      const name = btn.dataset.list;
      if (!lists[name]) return;
      const on = has(name, Number(btn.dataset.id));
      btn.classList.toggle("on", on);
      btn.setAttribute("aria-pressed", on);
      btn.title = TITLE[name][on ? 1 : 0];
      if (btn.classList.contains("labelled")) btn.textContent = LABEL[name][on ? 1 : 0];
    });
    document.querySelectorAll(".card[data-id]").forEach((card) => {
      card.classList.toggle("seen", has("watched", Number(card.dataset.id)));
    });
    document.querySelectorAll("[data-count]").forEach((badge) => {
      const count = (lists[badge.dataset.count] || []).length;
      badge.textContent = count;
      badge.hidden = count === 0;
    });
  }

  document.addEventListener("click", (event) => {
    const btn = event.target.closest(".mark[data-list]");
    if (!btn) return;
    event.preventDefault();
    const name = btn.dataset.list;
    const id = Number(btn.dataset.id);
    const adding = toggle(name, id);
    paint();
    const page = document.getElementById("list-page");
    if (page && !adding && page.dataset.list === name) renderListPage();
  });

  // ---------- trang danh sach ----------
  async function renderListPage() {
    const page = document.getElementById("list-page");
    if (!page) return;
    const name = page.dataset.list;
    const grid = document.getElementById("list-grid");
    const ids = lists[name];
    document.getElementById("list-empty").hidden = ids.length > 0;
    document.getElementById("list-actions").hidden = ids.length === 0;
    document.getElementById("list-recommend").href = "/for-you?ids=" + ids.slice(0, 15).join(",");
    if (!ids.length) { grid.innerHTML = ""; return; }
    try {
      const res = await fetch("/partial/cards?ids=" + ids.slice(0, 100).join(","));
      if (!res.ok) throw new Error();
      grid.innerHTML = await res.text();
      paint();
    } catch { grid.textContent = "Không tải được danh sách. Thử tải lại trang."; }
  }

  document.getElementById("list-clear")?.addEventListener("click", () => {
    const name = document.getElementById("list-page").dataset.list;
    if (!confirm("Xóa toàn bộ phim trong danh sách này?")) return;
    if (loggedIn) lists[name].forEach((id) => quiet(send(`/api/lists/${name}/${id}`, "DELETE")));
    setList(name, []);
    paint();
    renderListPage();
  });

  // ---------- chia se danh sach ----------
  async function setShare(name, on) {
    const res = await send(`/api/share/${name}`, on ? "POST" : "DELETE");
    if (!res.ok) throw new Error();
    return on ? (await res.json()).url : null;
  }

  async function copyText(input, button) {
    try {
      await navigator.clipboard.writeText(input.value);
    } catch {
      input.select();
      document.execCommand?.("copy");
    }
    const old = button.textContent;
    button.textContent = "Đã sao chép ✓";
    setTimeout(() => { button.textContent = old; }, 1600);
  }

  const shareBtn = document.getElementById("share-btn");
  if (shareBtn) {
    const name = document.getElementById("list-page").dataset.list;
    const box = document.getElementById("share-box");
    const input = document.getElementById("share-url");
    const show = (url) => { input.value = url || ""; box.hidden = !url; };
    quiet(fetch("/api/share").then((r) => (r.ok ? r.json() : {})).then((data) => show(data[name])));
    shareBtn.addEventListener("click", async () => {
      try {
        show(await setShare(name, true));
        input.select();
      } catch { alert("Không tạo được link chia sẻ. Thử đăng nhập lại."); }
    });
    document.getElementById("share-copy").addEventListener("click", (e) => copyText(input, e.currentTarget));
    document.getElementById("share-off").addEventListener("click", async () => {
      if (!confirm("Tắt chia sẻ? Link cũ sẽ ngừng hoạt động.")) return;
      try { await setShare(name, false); show(null); } catch { alert("Không tắt được, thử lại."); }
    });
  }

  document.querySelectorAll("[data-share-list]").forEach((line) => {
    const name = line.dataset.shareList;
    const input = line.querySelector("input");
    const copy = line.querySelector('[data-act="copy"]');
    const toggleBtn = line.querySelector('[data-act="toggle"]');
    copy.addEventListener("click", () => copyText(input, copy));
    toggleBtn.addEventListener("click", async () => {
      const turningOn = !input.value;
      if (!turningOn && !confirm("Tắt chia sẻ? Link cũ sẽ ngừng hoạt động.")) return;
      try {
        const url = await setShare(name, turningOn);
        input.value = url || "";
        input.hidden = copy.hidden = !url;
        toggleBtn.textContent = url ? "Tắt chia sẻ" : "Bật chia sẻ";
      } catch { alert("Không thực hiện được, thử tải lại trang."); }
    });
  });

  // ---------- phan hoi 👍 / 👎 ----------
  function clientId() {
    let id = store.get("mm_client", "");
    if (!/^[A-Za-z0-9_-]{8,40}$/.test(id)) {
      const bytes = new Uint8Array(12);
      crypto.getRandomValues(bytes);
      id = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
      store.set("mm_client", id);
    }
    return id;
  }

  document.querySelectorAll("[data-vote-source]").forEach(async (grid) => {
    const source = grid.dataset.voteSource;
    const context = Number(grid.dataset.voteContext || 0);
    const client = clientId();
    const paintVote = (box, vote) => {
      box.dataset.vote = vote;
      box.querySelectorAll("button").forEach((b) => {
        const on = Number(b.dataset.v) === vote;
        b.classList.toggle("on", on);
        b.setAttribute("aria-pressed", on);
      });
    };
    grid.addEventListener("click", async (event) => {
      const btn = event.target.closest(".vote button");
      if (!btn) return;
      const box = btn.closest(".vote");
      const before = Number(box.dataset.vote || 0);
      const vote = before === Number(btn.dataset.v) ? 0 : Number(btn.dataset.v);
      paintVote(box, vote);
      try {
        const res = await send("/api/feedback", "POST", {
          source, context, movie: Number(box.dataset.movie), vote, client,
        });
        if (!res.ok) throw new Error();
      } catch { paintVote(box, before); }
    });
    try {
      const res = await fetch(`/api/feedback?source=${source}&context=${context}&client=${client}`);
      const votes = res.ok ? await res.json() : {};
      grid.querySelectorAll(".vote").forEach((box) => paintVote(box, votes[box.dataset.movie] || 0));
    } catch { /* bo qua */ }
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
        paint();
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
  const PICKS = "mm_picks";
  const picker = document.getElementById("picker");
  const pickInput = document.getElementById("pick-input");
  let picks = [];
  const savePicks = () => store.set(PICKS, picks);
  const forYouUrl = (ids) => {
    let url = "/for-you?ids=" + ids.join(",");
    // Khach chua dang nhap: gui kem phim da xem de khong bi goi y lai
    if (!loggedIn && lists.watched.length) url += "&seen=" + lists.watched.slice(0, 400).join(",");
    return url;
  };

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
      location.href = forYouUrl(picks.map((p) => p.id));
    });
    document.getElementById("pick-clear").addEventListener("click", () => {
      picks = []; savePicks(); renderPicks();
    });
    document.getElementById("pick-from-fav").addEventListener("click", async () => {
      const ids = lists.fav.slice(0, 15);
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
    btn.onclick = () => { location.href = forYouUrl(picks.map((p) => p.id)); };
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
  paint();
  syncLists().then(() => { paint(); renderListPage(); });
})();
