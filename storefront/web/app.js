"use strict"
// Shop website (per-shop settings: shop.js). Prices, stock, orders and chat all come from the gateway (/shop/*); nothing is hard-coded here.
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)]
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`)
const vnd = n => Number(n).toLocaleString("vi-VN") + "đ"
const day = iso => iso ? iso.split("-").reverse().join("/") : ""
const main = $("#main")
const store = { get: (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d } catch { return d } }, set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)) } catch { } } }
const STATUS = { created: "Đã đặt", confirmed: "Đã xác nhận", shipping: "Đang giao", in_transit: "Đang giao", delivered: "Đã giao", cancelled: "Đã huỷ", returned: "Đã trả" }
const PAY = { COD: "Trả tiền khi nhận hàng", bank: "Chuyển khoản", momo: "Ví MoMo", zalopay: "Ví ZaloPay" }
const PHONE = /^0\d{9}$/
let products = [], cart = store.get("btc_cart", [])

async function api(path, body) {
  let r
  try { r = await fetch("/shop" + path, body ? { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) } : {}) }
  catch { throw Error("Không kết nối được cửa hàng. Vui lòng thử lại.") }
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw Object.assign(Error(data.detail?.message || "Thông tin chưa đúng, vui lòng kiểm tra lại."), { code: data.detail?.code, status: r.status })
  return data
}
let toastAt
function toast(s) { const t = $("#toast"); t.textContent = s; t.classList.add("on"); clearTimeout(toastAt); toastAt = setTimeout(() => t.classList.remove("on"), 2400) }
const cap = s => s ? s[0].toUpperCase() + s.slice(1) : ""
const pic = (p, color) => `anh/${SHOP.photo(p.sku, color)}.webp`
// A cart line names a product or one colour of it.
function find(sku) {
  for (const p of products) {
    if (p.sku === sku) return { p, stock: p, name: p.name }
    const v = p.variants.find(v => v.sku === sku)
    if (v) return { p, stock: v, color: v.color, name: `${p.name}, ${colour(v)[0].toLowerCase()}, cỡ ${v.size}` }
  }
}
const colour = v => SHOP.colors[v.color] || [v.color, "#999"]
const available = p => p.variants.length ? p.variants.some(v => v.in_stock) : p.in_stock
const price = p => `<b>${vnd(p.price_vnd)}</b>${p.price_vnd < p.list_price_vnd ? `<s>${vnd(p.list_price_vnd)}</s>` : ""}`
const back = x => x.restock_expected ? `Tạm hết, dự kiến có lại ${day(x.restock_expected)}` : "Tạm hết hàng"

function saveCart() {
  store.set("btc_cart", cart); const n = cart.reduce((a, l) => a + l.qty, 0)
  $("#count").textContent = n; $("#count").hidden = !n
}
function setQty(sku, qty) {
  const max = Math.min(20, find(sku)?.stock.qty ?? 0), line = cart.find(l => l.sku === sku), n = Math.min(qty, max)
  if (qty > max) toast(`Chỉ còn ${max} sản phẩm`)
  if (n <= 0) cart = cart.filter(l => l.sku !== sku); else if (line) line.qty = n; else cart.push({ sku, qty: n })
  saveCart()
}
const qtyBox = n => `<span class="qty"><button type="button" data-step="-1" aria-label="Bớt một">−</button><output aria-label="Số lượng">${n}</output><button type="button" data-step="1" aria-label="Thêm một">+</button></span>`

/* ---------- pages ---------- */
function home(group) {
  document.title = "Shop BTC: gia dụng, mẹ và bé, thời trang"
  const card = p => `<li class="card"><a href="#/san-pham/${p.sku}"><div class="pic"><img src="${pic(p)}" alt="" width="800" height="900" loading="lazy">${available(p) ? "" : '<span class="tag">Tạm hết hàng</span>'}</div>
    <h3>${esc(p.name)}</h3><p>${esc(cap(String(SHOP.line(p.attributes))))}</p><div class="price">${price(p)}</div></a></li>`
  const banner = (b, i) => {
    const p = products.find(p => p.sku === b.sku); if (!p) return ""
    const on = b.when(p), title = !on ? b.plain : typeof b.title === "function" ? b.title(p) : b.title, tag = i ? "h2" : "h1"
    return `<a class="banner" href="#/san-pham/${p.sku}"><img src="anh/${b.photo}.webp" alt=""><div><${tag}>${title}</${tag}><p>${esc(on ? b.text(p, vnd) : `Giá ${vnd(p.price_vnd)}.`)}</p><span class="btn">Xem ngay</span></div></a>`
  }
  main.innerHTML = `<div class="banners">${SHOP.banners.map(banner).join("")}</div>`
    + SHOP.groups.map(([id, title, prefix]) => `<section class="group" id="g-${id}"><h2>${title}</h2><ul class="grid">${products.filter(p => p.category.startsWith(prefix)).map(card).join("")}</ul></section>`).join("")
  if (group) $(`#g-${group}`)?.scrollIntoView()
}

function product(sku) {
  const p = products.find(p => p.sku === sku); if (!p) return missing()
  document.title = `${p.name} | ${SHOP.name}`
  const a = p.attributes, gift = p.gifts.map(g => find(g)?.name).filter(Boolean)
  const facts = SHOP.facts(a).filter(f => f[1])
  let n = 1
  const colours = [...new Set(p.variants.map(v => v.color))]
  main.innerHTML = `<div class="product"><img src="${pic(p)}" alt="${esc(p.name)}" width="800" height="900"><div><h1>${esc(p.name)}</h1><div class="price">${price(p)}</div>
    ${gift.length ? `<p class="note">Tặng kèm ${esc(gift.join(", "))}</p>` : ""}
    <dl class="facts">${facts.map(([k, v]) => `<div><dt>${k}</dt><dd>${esc(cap(String(v)))}</dd></div>`).join("")}</dl>
    ${p.variants.length ? `<fieldset><legend>Màu</legend>${colours.map(c => `<label class="choice"><input class="sr" type="radio" name="color" value="${c}"><i style="background:${colour({ color: c })[1]}"></i>${esc(colour({ color: c })[0])}</label>`).join("")}</fieldset><fieldset class="sizes"><legend>Cỡ</legend><div id="sizes"></div></fieldset>` : ""}
    ${available(p) ? `<div class="row">${qtyBox(1)}<button class="btn" type="button" id="add">Thêm vào giỏ</button></div>` : `<p>${back(p)}</p>`}
    <p style="margin-top:18px"><button class="text" type="button" data-ask="Tư vấn giúp mình ${esc(p.name)}">Hỏi tư vấn về sản phẩm này</button></p></div></div>`
  const sizes = () => {                                                                   // sizes of the chosen colour; keep the size when it is in stock
    const c = $("input[name=color]:checked").value, was = p.variants.find(v => v.sku === $("input[name=v]:checked")?.value)?.size
    $("#sizes").innerHTML = p.variants.filter(v => v.color === c).map(v => `<label class="choice"><input class="sr" type="radio" name="v" value="${v.sku}" ${v.in_stock ? "" : "disabled"} ${v.in_stock && v.size === was ? "checked" : ""}>${esc(v.size)}</label>`).join("")
    $(".product > img").src = pic(p, c); cost()
  }
  const cost = () => $(".product .price").innerHTML = price(p.variants.find(v => v.sku === $("input[name=v]:checked")?.value) || p)
  $("#sizes")?.addEventListener("change", cost)
  if (colours.length) { $(`input[name=color][value="${colours.includes("trang") ? "trang" : colours[0]}"]`).checked = true; sizes(); $$("input[name=color]").forEach(i => i.onchange = sizes) }
  $$("[data-step]").forEach(b => b.onclick = () => { n = Math.min(20, Math.max(1, n + +b.dataset.step)); $("output").textContent = n })
  $("#add")?.addEventListener("click", () => {
    if (colours.length && !$("input[name=v]:checked")) return toast("Chọn cỡ giúp em nhé")
    const sku = $("input[name=v]:checked")?.value || p.sku, had = cart.find(l => l.sku === sku)?.qty || 0
    setQty(sku, had + n); if ((cart.find(l => l.sku === sku)?.qty || 0) === had + n) toast("Đã thêm vào giỏ")
  })
}

const ship = SHOP.ship
const summary = q => `<div><span>Tiền hàng</span><b>${vnd(q.total_vnd)}</b></div><div><span>Phí giao</span><span>${ship(q)}</span></div><p class="note">${SHOP.shipNote(q)}</p><div class="total"><span>Tổng</span><span>${vnd(q.total_vnd)}</span></div>`
const empty = (title, text) => `<div class="page"><h1>${title}</h1><p>${text}</p><p style="margin-top:20px"><a class="btn" href="#/">Xem sản phẩm</a></p></div>`
const missing = () => { main.innerHTML = empty("Không tìm thấy trang này", "Sản phẩm có thể đã ngừng bán.") }

let cartTurn = 0
async function cartPage() {
  document.title = `Giỏ hàng | ${SHOP.name}`; const turn = ++cartTurn
  if (!cart.length) return main.innerHTML = empty("Giỏ hàng", "Giỏ đang trống.")
  const q = await api("/quote", { lines: cart }); if (turn !== cartTurn || !location.hash.startsWith("#/gio-hang")) return
  main.innerHTML = `<div class="page"><h1>Giỏ hàng</h1><div class="two"><ul class="lines">${cart.map((l, i) => { const f = find(l.sku)
    return `<li data-sku="${l.sku}"><img src="${pic(f.p, f.color)}" alt=""><div><a href="#/san-pham/${f.p.sku}">${esc(f.name)}</a><div class="row">${qtyBox(l.qty)}<button class="text" type="button" data-drop>Bỏ</button></div></div><b>${vnd(q.lines[i].line_total_vnd)}</b></li>` }).join("")}</ul>
    <div class="sum">${summary(q)}<a class="btn" href="#/thanh-toan">Đặt hàng</a></div></div></div>`
  $$(".lines li").forEach(li => {
    const sku = li.dataset.sku, now = () => cart.find(l => l.sku === sku)?.qty || 0
    $$("[data-step]", li).forEach(b => b.onclick = () => { setQty(sku, now() + +b.dataset.step); show(cartPage) })
    $("[data-drop]", li).onclick = () => { setQty(sku, 0); show(cartPage) }
  })
}

async function checkout() {
  document.title = `Đặt hàng | ${SHOP.name}`
  if (!cart.length) return cartPage()
  let q = await api("/quote", { lines: cart }); if (!location.hash.startsWith("#/thanh-toan")) return
  main.innerHTML = `<div class="page"><h1>Đặt hàng</h1><form class="two" id="order" novalidate><div>
    <label class="field"><span>Số điện thoại</span><input name="phone" inputmode="numeric" autocomplete="tel" maxlength="10" value="${esc(store.get("btc_phone", ""))}"></label>
    <label class="field"><span>Địa chỉ nhận hàng</span><input name="address" autocomplete="street-address" maxlength="300" placeholder="Số nhà, đường, phường, tỉnh hoặc thành phố"></label>
    <fieldset><legend>Cách trả tiền</legend>${Object.entries(PAY).map(([k, v], i) => `<label class="choice"><input class="sr" type="radio" name="payment" value="${k}" ${i ? "" : "checked"}>${v}</label>`).join("")}</fieldset>
    <p class="note">Cửa hàng mẫu: hãy dùng số và địa chỉ giả. Không có tiền nào bị trừ.</p></div>
    <div class="sum"><div id="sum">${summary(q)}</div><button class="btn">Đặt hàng</button><p class="error" role="alert"></p></div></form></div>`
  const f = $("#order"), err = $(".error"), btn = $("button.btn", f)
  // Some discounts are once per phone number: price again as soon as the phone is complete.
  const reprice = async () => { q = await api("/quote", { lines: cart, phone: f.phone.value.trim(), address: f.address.value.trim() || null }); $("#sum").innerHTML = summary(q) }
  if (PHONE.test(f.phone.value)) reprice().catch(() => { })
  f.phone.addEventListener("change", () => PHONE.test(f.phone.value.trim()) && reprice().catch(() => { }))
  f.onsubmit = async e => {
    e.preventDefault(); err.textContent = ""; const phone = f.phone.value.trim(), address = f.address.value.trim()
    if (!PHONE.test(phone)) { err.textContent = "Số điện thoại cần 10 chữ số và bắt đầu bằng 0."; return f.phone.focus() }
    if (address.length < 8) { err.textContent = "Vui lòng ghi đủ địa chỉ nhận hàng."; return f.address.focus() }
    btn.disabled = true
    try {
      const before = q.total_vnd; await reprice()
      if (q.total_vnd !== before) { err.textContent = "Tổng tiền đã đổi theo ưu đãi của số điện thoại này. Vui lòng xem lại rồi đặt."; return }
      const o = await api("/orders", { lines: cart, phone, address, payment: f.payment.value, total_vnd: q.total_vnd })
      const pay = f.payment.value; store.set("btc_phone", phone); cart = []; saveCart(); history.replaceState(null, "", "#/dat-xong"); document.title = `Đã đặt hàng | ${SHOP.name}`; loadProducts().catch(() => { })
      main.innerHTML = `<div class="page"><h1>Đã nhận đơn ${esc(o.order_id)}</h1><p>Tiền hàng ${vnd(o.total_vnd)}, phí giao ${ship(o).toLowerCase()}. Dự kiến giao ngày ${day(o.estimated_delivery)}.</p>
        ${pay === "COD" ? "" : `<p>Nhân viên sẽ gửi thông tin thanh toán qua ${PAY[pay].toLowerCase()}.</p>`}${o.needs_confirmation_call ? "<p>Nhân viên sẽ gọi xác nhận trước khi giao.</p>" : ""}<p class="row" style="margin-top:22px"><a class="btn" href="#/don-hang">Xem đơn của tôi</a><a class="text" href="#/">Mua tiếp</a></p></div>`
      scrollTo(0, 0); main.focus()
    } catch (e) { err.textContent = e.message } finally { btn.disabled = false }
  }
}

async function orders() {
  document.title = `Đơn của tôi | ${SHOP.name}`
  main.innerHTML = `<div class="page"><h1>Đơn của tôi</h1><form id="who" class="row" novalidate><label class="field" style="flex:1 1 220px;max-width:320px"><span>Số điện thoại đã đặt</span><input name="phone" inputmode="numeric" autocomplete="tel" maxlength="10" value="${esc(store.get("btc_phone", ""))}"></label><button class="btn" style="margin-top:12px">Xem đơn</button></form><p class="error" role="alert"></p><div id="list" aria-live="polite"></div></div>`
  const f = $("#who"), err = $(".error"), list = $("#list")
  const load = async () => {
    err.textContent = ""; const phone = f.phone.value.trim()
    if (!PHONE.test(phone)) return err.textContent = "Số điện thoại cần 10 chữ số và bắt đầu bằng 0."
    try {
      const { orders } = await api("/orders/search", { phone }); store.set("btc_phone", phone)
      list.innerHTML = orders.length ? orders.map(o => `<article class="order"><div class="row"><b>${esc(o.order_id)}</b><span>${STATUS[o.status] || esc(o.status)}</span></div>${o.lines.map(l => `<p>${l.qty} × ${esc(find(l.sku)?.name || l.name)}</p>`).join("")}<div class="row note"><span>${day(o.date)}${PAY[o.payment] ? ", " + PAY[o.payment].toLowerCase() : ""}</span><span>Tiền hàng <b>${vnd(o.total_vnd)}</b></span></div></article>`).join("") : "<p>Chưa có đơn nào với số này.</p>"
    } catch (e) { err.textContent = e.message }
  }
  f.onsubmit = e => { e.preventDefault(); load() }
  if (PHONE.test(f.phone.value)) await load()
}

/* ---------- routes ---------- */
async function show(page) { try { await page() } catch (e) { main.innerHTML = `<div class="page"><h1>Chưa tải được</h1><p>${esc(e.message)}</p><p style="margin-top:20px"><button class="btn" type="button" onclick="location.reload()">Thử lại</button></p></div>` } }
function route() {
  const [page, arg] = location.hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent)
  if (location.hash === "#main") return
  scrollTo(0, 0)
  show(() => ({ "": home, nhom: () => home(arg), "san-pham": () => product(arg), "gio-hang": cartPage, "thanh-toan": checkout, "don-hang": orders }[page] || missing)())
}
async function loadProducts() {
  products = (await api("/products?" + SHOP.skus.map(s => "sku=" + s).join("&"))).products
  cart = cart.filter(l => find(l.sku)?.stock.in_stock).map(l => ({ sku: l.sku, qty: Math.min(l.qty, find(l.sku).stock.qty) })); saveCart()
}
addEventListener("hashchange", route)

/* ---------- chat ---------- */
const chat = $("#chat"), chatLog = $("#log"), input = $("#text"), opener = $("#open-chat")
let session = null, busy = false, asked = ""
const bubble = (s, who = "") => { const p = document.createElement("p"); p.className = who; p.textContent = s; chatLog.append(p); chatLog.scrollTop = 1e9; return p }
function openChat(text = "") {
  chat.hidden = false; opener.hidden = true; opener.setAttribute("aria-expanded", "true"); asked = text
  if (!chatLog.children.length) hello()
  if (session || !needPhone()) input.value = text
  input.focus()
}
const needPhone = () => !session && !PHONE.test(store.get("btc_phone", ""))
function hello() {
  bubble(needPhone() ? "Chào anh/chị, cho em xin số điện thoại để lần sau em nhớ mình nha. Đây là cửa hàng mẫu nên dùng số giả cũng được." : "Chào anh/chị, mình cần tư vấn gì ạ?")
  input.placeholder = needPhone() ? "Số điện thoại" : "Nhắn gì đó"
}
function closeChat() { chat.hidden = true; opener.hidden = false; opener.setAttribute("aria-expanded", "false"); opener.focus() }
function ended(note) { session = null; $("#end-chat").hidden = true; bubble(note, "sys"); input.placeholder = "Nhắn gì đó" }
async function send(text) {
  if (!session) { session = (await api("/chat", { phone: store.get("btc_phone", "") })).session_id; $("#end-chat").hidden = false }
  const r = await fetch(`/shop/chat/${session}/messages`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ text }) })
  if (r.status === 404 || r.status === 409) { session = null; return send(text) }        // closed after a quiet spell: go on in a new one
  if (!r.ok) throw Error()
  const p = bubble("", "wait"), reader = r.body.pipeThrough(new TextDecoderStream()).getReader(); let buf = "", failed = false
  for (let x; !(x = await reader.read()).done;) {
    buf += x.value; const parts = buf.split("\n\n"); buf = parts.pop()
    for (const part of parts) { const e = JSON.parse(part.slice(6)); if (e.chunk) { p.textContent += e.chunk; chatLog.scrollTop = 1e9 } if (e.error) failed = true }
  }
  p.classList.remove("wait"); if (!p.textContent.trim()) p.remove()
  if (failed) throw Error()
  if (location.hash === "#/don-hang") show(orders)                                       // the agent may have just placed an order
}
$("#say").onsubmit = async e => {
  e.preventDefault(); const text = input.value.trim(); if (!text || busy) return
  if (needPhone()) {
    const phone = text.replace(/[\s.]/g, ""); input.value = ""; bubble(text, "me")
    if (!PHONE.test(phone)) return bubble("Số này chưa đúng ạ. Số điện thoại có 10 chữ số và bắt đầu bằng 0.")
    store.set("btc_phone", phone); bubble("Em cảm ơn ạ. Mình cần tư vấn gì ạ?"); input.placeholder = "Nhắn gì đó"; input.value = asked; return
  }
  busy = true; input.value = ""; bubble(text, "me")
  try { await send(text) } catch { $$(".wait", chatLog).forEach(p => p.remove()); bubble("Tin nhắn chưa gửi được, vui lòng gửi lại.", "sys"); input.value = text } finally { busy = false; input.focus() }
}
$("#end-chat").onclick = async () => {
  if (busy || !session) return
  const id = session; busy = true; $("#end-chat").disabled = true
  try { await api(`/chat/${id}/end`, {}); ended("Đã kết thúc trò chuyện. Lần sau nhắn lại, em vẫn nhớ mình.") } catch (e) { if (e.status === 404 || e.status === 409) ended("Đã kết thúc trò chuyện."); else bubble(e.message, "sys") }
  finally { busy = false; $("#end-chat").disabled = false }
}
opener.onclick = () => openChat(); $("#close-chat").onclick = closeChat
chat.addEventListener("keydown", e => e.key === "Escape" && closeChat())
addEventListener("click", e => { const b = e.target.closest("[data-ask]"); if (b) openChat(b.dataset.ask) })

saveCart(); show(async () => { await loadProducts(); route() })
