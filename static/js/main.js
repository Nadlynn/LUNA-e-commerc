/**
 * LUNA v10 — main.js
 * Complete, clean implementation - no duplicates
 */

/* ══════════════════════════════════════════════════════════════════════════
   1. THEME ENGINE
   ══════════════════════════════════════════════════════════════════════════ */
const THEME_KEY = "luna-theme";

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem(THEME_KEY, theme);
  document.querySelectorAll("[data-theme-icon]").forEach(el => {
    el.className = theme === "dark" ? "fas fa-sun" : "fas fa-moon";
  });
}

function toggleTheme() {
  const current = document.documentElement.getAttribute("data-theme") || "light";
  applyTheme(current === "dark" ? "light" : "dark");
}

// Apply saved theme on every page (except landing which forces light)
(function() {
  const isLanding = document.querySelector('.l-nav') !== null;
  if (!isLanding) {
    applyTheme(localStorage.getItem(THEME_KEY) || "light");
  }
})();

/* ══════════════════════════════════════════════════════════════════════════
   2. SIDEBAR TOGGLE (mobile)
   ══════════════════════════════════════════════════════════════════════════ */
const hamburger       = document.getElementById("hamburger");
const sidebar         = document.getElementById("sidebar");
const sidebarOverlay  = document.getElementById("sidebar-overlay");

hamburger?.addEventListener("click", () => {
  sidebar?.classList.toggle("mobile-open");
  sidebarOverlay?.classList.toggle("visible");
});
sidebarOverlay?.addEventListener("click", () => {
  sidebar?.classList.remove("mobile-open");
  sidebarOverlay?.classList.remove("visible");
});

/* ══════════════════════════════════════════════════════════════════════════
   3. USER DROPDOWN
   ══════════════════════════════════════════════════════════════════════════ */
const userTrigger  = document.getElementById("user-trigger");
const userDropdown = document.getElementById("user-dropdown");

userTrigger?.addEventListener("click", e => {
  e.stopPropagation();
  userDropdown?.classList.toggle("open");
});
document.addEventListener("click", () => {
  userDropdown?.classList.remove("open");
});
userTrigger?.addEventListener("keydown", e => {
  if (e.key === "Enter" || e.key === " ") userDropdown?.classList.toggle("open");
});

/* ══════════════════════════════════════════════════════════════════════════
   4. CART DRAWER
   ══════════════════════════════════════════════════════════════════════════ */
function openCartDrawer() {
  document.getElementById("cart-drawer-overlay")?.classList.add("open");
  document.getElementById("cart-drawer")?.classList.add("open");
  document.body.style.overflow = "hidden";
  loadCartDrawer();
}

function closeCartDrawer() {
  document.getElementById("cart-drawer-overlay")?.classList.remove("open");
  document.getElementById("cart-drawer")?.classList.remove("open");
  document.body.style.overflow = "";
}

// Wire cart button - DOMContentLoaded to ensure elements exist
document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("cart-drawer-close")?.addEventListener("click", closeCartDrawer);
  document.getElementById("cart-drawer-overlay")?.addEventListener("click", closeCartDrawer);
  document.getElementById("btn-open-cart")?.addEventListener("click", openCartDrawer);
});

async function loadCartDrawer() {
  const body   = document.getElementById("cart-drawer-body");
  const footer = document.getElementById("cart-drawer-footer");
  if (!body) return;
  body.innerHTML = `<div class="cart-empty"><i class="fas fa-spinner fa-spin"></i><p>Memuat...</p></div>`;
  try {
    const res  = await fetch("/cart/data");
    const data = await res.json();
    if (!data.items || !data.items.length) {
      body.innerHTML = `
        <div class="cart-empty">
          <i class="fas fa-shopping-bag" style="font-size:40px;color:var(--sand);margin-bottom:12px"></i>
          <p style="color:var(--text-muted)">Keranjang belanja kosong</p>
          <a href="/products" class="btn btn-primary btn-sm" style="margin-top:12px">
            <i class="fas fa-store"></i> Mulai Belanja
          </a>
        </div>`;
      if (footer) footer.style.display = "none";
      return;
    }
    if (footer) footer.style.display = "";
    // Tambahkan fungsi ini di paling atas main.js (setelah comment THEME ENGINE)
function getProductImageJS(productName, category) {
    const name = String(productName || '').toLowerCase();
    const cat = String(category || '').toLowerCase();

    if (cat.includes('books') || cat.includes('buku')) return "https://i.pinimg.com/736x/0c/75/30/0c7530ffcf771c3db1263da7a101ea29.jpg";
    if (cat.includes('sports') || cat.includes('olahraga')) return "https://i.pinimg.com/1200x/39/4a/85/394a8514c21be4c0fc80e3d2a9879019.jpg";
    if (cat.includes('clothing') || cat.includes('fashion') || cat.includes('pakaian')) return "https://i.pinimg.com/736x/df/0c/3c/df0c3c969fa851a6d770c3181cca38d5.jpg";
    if (cat.includes('electronics') || cat.includes('elektronik')) return "https://i.pinimg.com/736x/20/d2/10/20d2108ad4a73517ccfc3c9cff89db83.jpg";
    if (cat.includes('toys') || cat.includes('mainan')) return "https://i.pinimg.com/736x/89/92/dc/8992dcf6c434376b80788ed57b04838a.jpg";
    if (cat.includes('home') || cat.includes('kitchen') || cat.includes('dapur')) return "https://i.pinimg.com/1200x/d4/6e/0c/d46e0cf14a0c4a6bd1d78a83db8cfa02.jpg";
    if (cat.includes('beauty') || cat.includes('kecantikan')) return "https://i.pinimg.com/1200x/9d/1e/91/9d1e917e7a91eff99de0ff89999b2e04.jpg";
    
    return "https://picsum.photos/id/201/80/80";
}

// Di dalam loadCartDrawer(), ganti bagian render cart-item
body.innerHTML = data.items.map(item => `
  <div class="cart-item" style="display:flex;gap:12px;padding:12px 0;border-bottom:1px solid var(--sand);align-items:center">
    <div style="width:56px;height:56px;border-radius:8px;overflow:hidden;flex-shrink:0">
      <img src="${item.image_url || getProductImageJS(item.product_name, item.category)}" 
           alt="${item.product_name}" 
           style="width:100%;height:100%;object-fit:cover;">
    </div>
    <div class="cart-item-info" style="flex:1">
      <div class="cart-item-name">${item.product_name}</div>
      <div class="cart-item-price">${formatRupiah(item.net_price)}</div>
      <div style="display:flex;align-items:center;gap:8px;margin-top:6px">
        <button class="qty-btn" onclick="updateCartQty('${item.product_id}', ${item.quantity - 1})" style="width:22px;height:22px;font-size:14px">−</button>
        <span style="font-size:13px;font-weight:500">${item.quantity}</span>
        <button class="qty-btn" onclick="updateCartQty('${item.product_id}', ${item.quantity + 1})" style="width:22px;height:22px;font-size:14px">+</button>
        <span style="font-size:11px;color:var(--text-muted)">${formatRupiah(item.subtotal)}</span>
      </div>
    </div>
    <button class="cart-item-remove" onclick="removeFromCart('${item.product_id}')" title="Hapus">
      <i class="fas fa-times"></i>
    </button>
  </div>`).join("");
    const totalEl = document.getElementById("cart-total-val");
    if (totalEl) totalEl.textContent = formatRupiah(data.total);
    // Update badge
    updateCartBadge(data.cart_count);
  } catch(e) {
    body.innerHTML = `<div class="cart-empty"><i class="fas fa-exclamation-circle"></i><p>Gagal memuat keranjang.</p></div>`;
  }
}

async function removeFromCart(productId) {
  await fetch("/cart/remove", {
    method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({product_id: productId})
  });
  loadCartDrawer();
  showToast("Item dihapus dari keranjang.", "info");
}

async function updateCartQty(productId, newQty) {
  if (newQty < 1) { removeFromCart(productId); return; }
  // Re-add with exact quantity: remove then add
  await fetch("/cart/remove", {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({product_id:productId})});
  await fetch("/cart/add", {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({product_id:productId,quantity:newQty})});
  loadCartDrawer();
}

async function addToCart(productId, quantity=1) {
  try {
    const res  = await fetch("/cart/add", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({product_id: productId, quantity})
    });
    const data = await res.json();
    if (data.ok) {
      updateCartBadge(data.cart_count);
      showToast("Ditambahkan ke keranjang 🛒", "success");
    }
  } catch(_) { showToast("Gagal menambahkan ke keranjang.", "danger"); }
}

function updateCartBadge(count) {
  document.querySelectorAll(".cart-badge").forEach(el => {
    el.textContent = count;
    el.style.display = count > 0 ? "flex" : "none";
  });
}

/* ══════════════════════════════════════════════════════════════════════════
   5. FLASH MESSAGES
   ══════════════════════════════════════════════════════════════════════════ */
document.querySelectorAll(".flash").forEach(el => {
  const close = el.querySelector(".flash-close");
  const dismiss = () => { el.style.opacity="0"; setTimeout(()=>el.remove(),300); };
  close?.addEventListener("click", dismiss);
  setTimeout(dismiss, 5000);
});

/* ══════════════════════════════════════════════════════════════════════════
   6. NOTIFICATIONS
   ══════════════════════════════════════════════════════════════════════════ */
let notifLoaded = false;

function openNotifPanel() {
  const panel = document.getElementById("notif-panel");
  if (!panel) return;
  const isOpen = panel.classList.contains("open");
  // Close cart drawer if open
  document.getElementById("cart-drawer")?.classList.remove("open");
  document.getElementById("cart-drawer-overlay")?.classList.remove("open");
  document.body.style.overflow = "";
  // Toggle notif panel
  panel.classList.toggle("open", !isOpen);
  if (!isOpen) loadNotifications(); // always refresh
}

function closeNotifPanel() {
  document.getElementById("notif-panel")?.classList.remove("open");
}

async function loadNotifications() {
  try {
    const res   = await fetch("/api/notifications");
    const data  = await res.json();
    const list  = document.getElementById("notif-list");
    // Update badges
    document.querySelectorAll(".notif-badge, #notif-badge-top").forEach(b => {
      b.textContent = data.unread;
      b.style.display = data.unread > 0 ? "flex" : "none";
    });
    if (!list) return;
    if (!data.notifications || !data.notifications.length) {
      list.innerHTML = `
        <div style="padding:32px 20px;text-align:center;color:var(--text-muted)">
          <i class="fas fa-bell-slash" style="font-size:28px;display:block;margin-bottom:10px"></i>
          <div style="font-size:13px">Belum ada notifikasi</div>
        </div>`;
      return;
    }
    list.innerHTML = data.notifications.map(n => `
      <div class="notif-item ${n.is_read ? '' : 'unread'}"
           onclick="handleNotifClick(${n.id}, '${n.url || ''}')">
        <div class="notif-icon ${n.color || 'tc'}">
          <i class="fas ${n.icon || 'fa-bell'}"></i>
        </div>
        <div class="notif-content">
          <div class="notif-name">${n.title}</div>
          <div class="notif-body">${n.body}</div>
          <div class="notif-time">
            <i class="fas fa-clock" style="margin-right:3px;font-size:9px"></i>${n.time || ''}
          </div>
        </div>
        ${n.is_read ? '' : '<div class="notif-dot"></div>'}
      </div>`).join("");
  } catch(e) {
    console.warn("Notification load failed:", e);
  }
}

function handleNotifClick(nid, url) {
  // Mark as read
  fetch("/api/notifications/mark-read", {
    method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({id: nid})
  });
  // Update UI immediately
  event?.currentTarget?.classList.remove("unread");
  event?.currentTarget?.querySelector(".notif-dot")?.remove();
  // Navigate
  closeNotifPanel();
  if (url && url !== "" && url !== "None" && url !== "undefined") {
    window.location.href = url;
  }
}

async function markAllRead() {
  await fetch("/api/notifications/mark-read", {
    method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({id: null})
  });
  document.querySelectorAll(".notif-item").forEach(el => {
    el.classList.remove("unread");
    el.querySelector(".notif-dot")?.remove();
  });
  document.querySelectorAll(".notif-badge, #notif-badge-top").forEach(b => b.style.display="none");
  showToast("Semua notifikasi ditandai dibaca.", "success");
}

// Wire notification button
document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("btn-open-notif")?.addEventListener("click", e => {
    e.stopPropagation();
    openNotifPanel();
  });
  // Close when clicking outside
  document.addEventListener("click", e => {
    const panel = document.getElementById("notif-panel");
    const btn   = document.getElementById("btn-open-notif");
    if (panel?.classList.contains("open") && !panel.contains(e.target) && e.target !== btn) {
      closeNotifPanel();
    }
  });
  // Load unread count on page load
  if (document.getElementById("btn-open-notif")) {
    fetch("/api/notifications")
      .then(r=>r.json())
      .then(d => {
        document.querySelectorAll(".notif-badge, #notif-badge-top").forEach(b => {
          b.textContent = d.unread;
          b.style.display = d.unread > 0 ? "flex" : "none";
        });
      }).catch(()=>{});
  }
});

/* Search handled in base.html inline script */

/* ══════════════════════════════════════════════════════════════════════════
   8. DELETE MODAL
   ══════════════════════════════════════════════════════════════════════════ */
document.addEventListener("click", e => {
  const btn = e.target.closest(".btn-delete");
  if (!btn) return;
  e.preventDefault();
  e.stopPropagation();
  const overlay    = document.getElementById("modal-overlay");
  const deleteName = document.getElementById("delete-name");
  const deleteForm = document.getElementById("delete-form");
  if (deleteName) deleteName.textContent = btn.dataset.name || btn.dataset.id || "item ini";
  if (deleteForm) {
    deleteForm.action  = btn.dataset.url || "";
    deleteForm.method  = "POST";
  }
  overlay?.classList.add("open");
});

document.getElementById("modal-cancel")?.addEventListener("click", () => {
  document.getElementById("modal-overlay")?.classList.remove("open");
});

document.getElementById("modal-overlay")?.addEventListener("click", e => {
  if (e.target.id === "modal-overlay")
    document.getElementById("modal-overlay").classList.remove("open");
});

/* ══════════════════════════════════════════════════════════════════════════
   9. TABS (profile, admin)
   ══════════════════════════════════════════════════════════════════════════ */
function initAdminTabs(containerId) {
  const container = document.getElementById(containerId);
  if (!container) return;
  const btns   = container.querySelectorAll("[data-tab-btn]");
  const panels = container.querySelectorAll("[data-tab-panel]");
  btns.forEach(btn => {
    btn.addEventListener("click", () => {
      btns.forEach(b => b.classList.remove("active"));
      panels.forEach(p => p.hidden = true);
      btn.classList.add("active");
      const target = document.getElementById(btn.dataset.tabBtn);
      if (target) target.hidden = false;
    });
  });
}

// Profile tabs
document.querySelectorAll(".tab-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    const target = btn.dataset.tab;
    document.querySelectorAll(".tab-btn").forEach(b => {
      b.setAttribute("aria-selected", b.dataset.tab === target ? "true" : "false");
    });
    document.querySelectorAll(".tab-panel").forEach(p => {
      p.hidden = p.id !== target;
    });
  });
});
// Open first tab by default
document.querySelector(".tab-btn")?.click();

/* ══════════════════════════════════════════════════════════════════════════
   10. HELPERS
   ══════════════════════════════════════════════════════════════════════════ */
function formatRupiah(val) {
  if (!val && val !== 0) return "Rp 0";
  return "Rp " + Math.round(parseFloat(val)).toLocaleString("id-ID");
}

function getCatEmoji(cat) {
  const map = {
    "Books":"📚","Sports":"🏃","Clothing":"👗","Electronics":"💻",
    "Toys":"🧸","Home & Kitchen":"🍳","Beauty":"💄",
    // aliases
    "Buku":"📚","Fashion":"👗","Elektronik":"💻","Kecantikan":"💄",
    "Peralatan Dapur":"🍳","Furnitur":"🪑","Outdoor":"⛺","Kesehatan":"💊",
  };
  return map[cat] || "📦";
}

function showToast(message, type="info", duration=3500) {
  const existing = document.querySelector(".luna-toast");
  existing?.remove();
  const toast = document.createElement("div");
  toast.className = "luna-toast";
  const colors = {
    success:"var(--success)","danger":"var(--danger)",
    warning:"var(--warning)","info":"var(--terracotta)"
  };
  const icons  = {success:"fa-check-circle",danger:"fa-exclamation-circle",warning:"fa-exclamation-triangle",info:"fa-info-circle"};
  toast.style.cssText = `
    position:fixed; bottom:24px; right:24px; z-index:9999;
    background:var(--charcoal); color:#fff;
    padding:12px 20px; max-width:320px;
    font-size:13px; letter-spacing:.3px; line-height:1.4;
    box-shadow:0 4px 20px rgba(0,0,0,.3);
    display:flex; align-items:center; gap:10px;
    animation:slideUp .3s ease;
    border-left:3px solid ${colors[type] || colors.info};
  `;
  toast.innerHTML = `<i class="fas ${icons[type]||icons.info}" style="color:${colors[type]||colors.info};flex-shrink:0"></i>${message}`;
  document.body.appendChild(toast);
  setTimeout(() => { toast.style.opacity="0"; toast.style.transition="opacity .3s"; setTimeout(()=>toast.remove(),300); }, duration);
}

/* ══════════════════════════════════════════════════════════════════════════
   11. AVATAR UPLOAD (all roles)
   ══════════════════════════════════════════════════════════════════════════ */
function autoUploadAvatar(input) {
  if (!input.files || !input.files[0]) return;
  const file = input.files[0];
  if (file.size > 2*1024*1024) { showToast("Foto terlalu besar. Maks. 2MB.","warning"); return; }
  const reader = new FileReader();
  reader.onload = e => {
    document.querySelectorAll(".profile-avatar,.profile-avatar-img").forEach(el => {
      if (el.tagName === "IMG") { el.src = e.target.result; }
      else {
        el.innerHTML = `<img src="${e.target.result}" style="width:100%;height:100%;object-fit:cover;border-radius:50%"/>`;
      }
    });
  };
  reader.readAsDataURL(file);
  const form = input.closest("form");
  if (form) form.submit();
}

function previewAvatar(input) { autoUploadAvatar(input); }

/* ══════════════════════════════════════════════════════════════════════════
   12. KEYFRAMES (inject once)
   ══════════════════════════════════════════════════════════════════════════ */
if (!document.getElementById("luna-keyframes")) {
  const style = document.createElement("style");
  style.id = "luna-keyframes";
  style.textContent = `
    @keyframes slideDown { from{transform:translateY(-12px);opacity:0} to{transform:translateY(0);opacity:1} }
    @keyframes slideUp   { from{transform:translateY(12px);opacity:0}  to{transform:translateY(0);opacity:1} }
    @keyframes pulse     { 0%,100%{opacity:.7} 50%{opacity:.3} }
  `;
  document.head.appendChild(style);
}

/* =============================================
   WISHLIST BADGE & TOGGLE - DITAMBAHKAN
   ============================================= */

function updateWishlistBadge(count) {
  document.querySelectorAll(".wishlist-badge, #wishlist-badge-top, .nav-badge.wishlist").forEach(el => {
    if (el) {
      el.textContent = count;
      el.style.display = count > 0 ? "flex" : "none";
    }
  });
}

async function toggleWishlist(productId, btn) {
  try {
    const res = await fetch("/wishlist/toggle", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({product_id: productId})
    });
    const data = await res.json();
    
    if (data.ok) {
      updateWishlistBadge(data.count);
      
      const message = data.action === "added" 
        ? "❤️ Ditambahkan ke Wishlist" 
        : "❤️ Dihapus dari Wishlist";
      
      showToast(message, "success");
      
      // Refresh wishlist page jika sedang membuka wishlist
      if (window.location.pathname.includes("/wishlist")) {
        setTimeout(() => location.reload(), 400);
      }
    }
  } catch(e) {
    showToast("Gagal mengupdate wishlist", "danger");
  }
}

// Auto update badge saat halaman dimuat
document.addEventListener("DOMContentLoaded", function() {
  // Coba ambil jumlah wishlist dari server
  fetch("/wishlist")
    .then(response => response.text())
    .then(html => {
      const match = html.match(/(\d+)\s+produk tersimpan/);
      if (match) {
        updateWishlistBadge(parseInt(match[1]));
      }
    })
    .catch(() => {});
});