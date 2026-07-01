const state = {
  products: [],
  cart: new Map(),
  token: localStorage.getItem("shopline_token") || "",
  user: JSON.parse(localStorage.getItem("shopline_user") || "null"),
  authMode: "login",
};

const els = {
  productGrid: document.querySelector("#productGrid"),
  categoryFilter: document.querySelector("#categoryFilter"),
  searchInput: document.querySelector("#searchInput"),
  sortFilter: document.querySelector("#sortFilter"),
  cartItems: document.querySelector("#cartItems"),
  cartCount: document.querySelector("#cartCount"),
  cartTotal: document.querySelector("#cartTotal"),
  accountStatus: document.querySelector("#accountStatus"),
  logoutButton: document.querySelector("#logoutButton"),
  authForm: document.querySelector("#authForm"),
  authButton: document.querySelector("#authButton"),
  loginTab: document.querySelector("#loginTab"),
  registerTab: document.querySelector("#registerTab"),
  nameField: document.querySelector("#nameField"),
  fullNameInput: document.querySelector("#fullNameInput"),
  emailInput: document.querySelector("#emailInput"),
  passwordInput: document.querySelector("#passwordInput"),
  checkoutForm: document.querySelector("#checkoutForm"),
  shipName: document.querySelector("#shipName"),
  shipAddress: document.querySelector("#shipAddress"),
  shipCity: document.querySelector("#shipCity"),
  shipState: document.querySelector("#shipState"),
  shipPostal: document.querySelector("#shipPostal"),
  ordersList: document.querySelector("#ordersList"),
  refreshOrders: document.querySelector("#refreshOrders"),
  dialog: document.querySelector("#productDialog"),
  closeDialog: document.querySelector("#closeDialog"),
  dialogContent: document.querySelector("#dialogContent"),
  toast: document.querySelector("#toast"),
};

function money(cents, currency = "USD") {
  return new Intl.NumberFormat("en-US", { style: "currency", currency }).format(cents / 100);
}

function showToast(message) {
  els.toast.textContent = message;
  els.toast.classList.remove("hidden");
  window.setTimeout(() => els.toast.classList.add("hidden"), 3200);
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function authHeaders() {
  return state.token ? { Authorization: `Bearer ${state.token}` } : {};
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(),
      ...(options.headers || {}),
    },
  });
  const text = await response.text();
  const data = text ? JSON.parse(text) : null;
  if (!response.ok) {
    throw new Error(data?.detail || "Request failed");
  }
  return data;
}

function updateAccountUi() {
  if (state.user) {
    els.accountStatus.textContent = state.user.full_name;
    els.logoutButton.classList.remove("hidden");
    els.shipName.value ||= state.user.full_name;
    loadOrders();
  } else {
    els.accountStatus.textContent = "Guest";
    els.logoutButton.classList.add("hidden");
    els.ordersList.textContent = "Login to view orders.";
    els.ordersList.classList.add("empty");
  }
}

function setAuthMode(mode) {
  state.authMode = mode;
  els.loginTab.classList.toggle("active", mode === "login");
  els.registerTab.classList.toggle("active", mode === "register");
  els.nameField.classList.toggle("hidden", mode === "login");
  els.authButton.textContent = mode === "login" ? "Login" : "Create account";
  els.passwordInput.autocomplete = mode === "login" ? "current-password" : "new-password";
}

function populateCategories() {
  const categories = [...new Set(state.products.map((product) => product.category))].sort();
  els.categoryFilter.innerHTML = '<option value="">All</option>';
  for (const category of categories) {
    const option = document.createElement("option");
    option.value = category;
    option.textContent = category;
    els.categoryFilter.append(option);
  }
}

async function loadProducts() {
  const params = new URLSearchParams();
  if (els.searchInput.value.trim()) params.set("search", els.searchInput.value.trim());
  if (els.categoryFilter.value) params.set("category", els.categoryFilter.value);
  params.set("sort", els.sortFilter.value);

  state.products = await api(`/api/products?${params.toString()}`, { headers: {} });
  renderProducts();
  if (els.categoryFilter.options.length <= 1) populateCategories();
}

function renderProducts() {
  els.productGrid.innerHTML = "";
  if (!state.products.length) {
    els.productGrid.innerHTML = '<p class="empty">No products match your filters.</p>';
    return;
  }

  for (const product of state.products) {
    const card = document.createElement("article");
    card.className = "product-card";
    card.innerHTML = `
      <img src="${escapeHtml(product.image_url)}" alt="${escapeHtml(product.name)}" />
      <div class="product-body">
        <div class="product-meta">
          <span class="category">${escapeHtml(product.category)}</span>
          <span class="price">${escapeHtml(product.price)}</span>
        </div>
        <div>
          <h3>${escapeHtml(product.name)}</h3>
          <p class="description">${escapeHtml(product.description)}</p>
        </div>
        <div class="rating-line">${ratingLabel(product.average_rating)} (${product.rating_count})</div>
        <p class="muted">${product.inventory} in stock</p>
        <div class="actions">
          <button class="primary" type="button" data-add="${product.id}">Add</button>
          <button class="secondary" type="button" data-view="${product.slug}">Details</button>
        </div>
      </div>
    `;
    els.productGrid.append(card);
  }
}

function ratingLabel(value) {
  return Number(value || 0) ? `${Number(value).toFixed(1)}/5` : "New";
}

function cartProduct(id) {
  return state.products.find((product) => product.id === Number(id));
}

function addToCart(id) {
  const product = cartProduct(id);
  if (!product) return;
  const current = state.cart.get(product.id)?.quantity || 0;
  if (current >= product.inventory) {
    showToast("No more stock available for this product.");
    return;
  }
  state.cart.set(product.id, { product, quantity: current + 1 });
  renderCart();
}

function changeQuantity(id, delta) {
  const entry = state.cart.get(Number(id));
  if (!entry) return;
  const next = entry.quantity + delta;
  if (next <= 0) {
    state.cart.delete(Number(id));
  } else if (next <= entry.product.inventory) {
    entry.quantity = next;
  }
  renderCart();
}

function renderCart() {
  const entries = [...state.cart.values()];
  const count = entries.reduce((sum, entry) => sum + entry.quantity, 0);
  const total = entries.reduce((sum, entry) => sum + entry.quantity * entry.product.price_cents, 0);

  els.cartCount.textContent = `${count} ${count === 1 ? "item" : "items"}`;
  els.cartTotal.textContent = money(total);

  if (!entries.length) {
    els.cartItems.textContent = "No products selected.";
    els.cartItems.classList.add("empty");
    return;
  }

  els.cartItems.classList.remove("empty");
  els.cartItems.innerHTML = entries
    .map(
      ({ product, quantity }) => `
        <div class="cart-line">
          <div>
            <strong>${escapeHtml(product.name)}</strong>
            <p class="muted">${quantity} x ${escapeHtml(product.price)}</p>
          </div>
          <div>
            <button type="button" data-dec="${product.id}">-</button>
            <button type="button" data-inc="${product.id}">+</button>
          </div>
        </div>
      `,
    )
    .join("");
}

async function openProduct(slug) {
  const product = await api(`/api/products/${slug}`, { headers: {} });
  const ratings = await api(`/api/products/${product.id}/ratings`, { headers: {} });
  els.dialogContent.innerHTML = `
    <div class="dialog-grid">
      <img src="${escapeHtml(product.image_url)}" alt="${escapeHtml(product.name)}" />
      <div>
        <p class="category">${escapeHtml(product.category)}</p>
        <h2>${escapeHtml(product.name)}</h2>
        <p class="price">${escapeHtml(product.price)}</p>
        <p class="description">${escapeHtml(product.description)}</p>
        <p class="rating-line">${ratingLabel(product.average_rating)} (${product.rating_count})</p>
        <button class="primary" type="button" data-add="${product.id}">Add to cart</button>
        <form class="rating-form" data-rate="${product.id}">
          <label>
            Rating
            <select name="score">
              <option value="5">5 - Excellent</option>
              <option value="4">4 - Good</option>
              <option value="3">3 - Okay</option>
              <option value="2">2 - Poor</option>
              <option value="1">1 - Bad</option>
            </select>
          </label>
          <label>
            Comment
            <textarea name="comment" rows="3" placeholder="Share your experience"></textarea>
          </label>
          <button class="secondary" type="submit">Submit rating</button>
        </form>
        <div class="rating-list">
          ${renderRatings(ratings)}
        </div>
      </div>
    </div>
  `;
  els.dialog.showModal();
}

function renderRatings(ratings) {
  if (!ratings.length) return '<p class="empty">No ratings yet.</p>';
  return ratings
    .map(
      (rating) => `
        <div class="review">
          <strong>${rating.score}/5 ${escapeHtml(rating.user_name)}</strong>
          <p class="description">${escapeHtml(rating.comment || "No comment provided.")}</p>
        </div>
      `,
    )
    .join("");
}

async function loadOrders() {
  if (!state.token) return;
  const orders = await api("/api/orders");
  if (!orders.length) {
    els.ordersList.textContent = "No orders yet.";
    els.ordersList.classList.add("empty");
    return;
  }
  els.ordersList.classList.remove("empty");
  els.ordersList.innerHTML = orders
    .map(
      (order) => `
        <div class="order-line">
          <div>
            <strong>Order #${order.id}</strong>
            <p class="muted">${escapeHtml(order.status)} - ${new Date(order.created_at).toLocaleString()}</p>
          </div>
          <strong>${escapeHtml(order.total)}</strong>
        </div>
      `,
    )
    .join("");
}

els.productGrid.addEventListener("click", (event) => {
  const addId = event.target.dataset.add;
  const viewSlug = event.target.dataset.view;
  if (addId) addToCart(addId);
  if (viewSlug) openProduct(viewSlug).catch((error) => showToast(error.message));
});

els.cartItems.addEventListener("click", (event) => {
  const inc = event.target.dataset.inc;
  const dec = event.target.dataset.dec;
  if (inc) changeQuantity(inc, 1);
  if (dec) changeQuantity(dec, -1);
});

els.dialogContent.addEventListener("click", (event) => {
  const addId = event.target.dataset.add;
  if (addId) addToCart(addId);
});

els.dialogContent.addEventListener("submit", async (event) => {
  if (!event.target.matches("[data-rate]")) return;
  event.preventDefault();
  if (!state.token) {
    showToast("Login before rating products.");
    return;
  }
  const productId = event.target.dataset.rate;
  const formData = new FormData(event.target);
  try {
    await api(`/api/products/${productId}/ratings`, {
      method: "POST",
      body: JSON.stringify({
        score: Number(formData.get("score")),
        comment: formData.get("comment") || "",
      }),
    });
    showToast("Rating saved.");
    els.dialog.close();
    await loadProducts();
  } catch (error) {
    showToast(error.message);
  }
});

els.authForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const payload = {
    email: els.emailInput.value,
    password: els.passwordInput.value,
  };
  if (state.authMode === "register") payload.full_name = els.fullNameInput.value;

  try {
    const data = await api(`/api/auth/${state.authMode}`, {
      method: "POST",
      body: JSON.stringify(payload),
      headers: {},
    });
    state.token = data.access_token;
    state.user = data.user;
    localStorage.setItem("shopline_token", state.token);
    localStorage.setItem("shopline_user", JSON.stringify(state.user));
    updateAccountUi();
    els.authForm.reset();
    showToast(state.authMode === "login" ? "Logged in." : "Account created.");
  } catch (error) {
    showToast(error.message);
  }
});

els.checkoutForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!state.token) {
    showToast("Login before checkout.");
    return;
  }
  const items = [...state.cart.values()].map((entry) => ({
    product_id: entry.product.id,
    quantity: entry.quantity,
  }));
  if (!items.length) {
    showToast("Add products before checkout.");
    return;
  }

  try {
    const order = await api("/api/orders", {
      method: "POST",
      body: JSON.stringify({
        items,
        shipping: {
          name: els.shipName.value,
          address: els.shipAddress.value,
          city: els.shipCity.value,
          state: els.shipState.value,
          postal_code: els.shipPostal.value,
        },
      }),
    });
    state.cart.clear();
    renderCart();
    await loadProducts();
    await loadOrders();
    showToast(`Order #${order.id} placed.`);
  } catch (error) {
    showToast(error.message);
  }
});

els.loginTab.addEventListener("click", () => setAuthMode("login"));
els.registerTab.addEventListener("click", () => setAuthMode("register"));
els.logoutButton.addEventListener("click", () => {
  state.token = "";
  state.user = null;
  localStorage.removeItem("shopline_token");
  localStorage.removeItem("shopline_user");
  updateAccountUi();
  showToast("Logged out.");
});
els.closeDialog.addEventListener("click", () => els.dialog.close());
els.refreshOrders.addEventListener("click", () => loadOrders().catch((error) => showToast(error.message)));
els.searchInput.addEventListener("input", () => loadProducts().catch((error) => showToast(error.message)));
els.categoryFilter.addEventListener("change", () => loadProducts().catch((error) => showToast(error.message)));
els.sortFilter.addEventListener("change", () => loadProducts().catch((error) => showToast(error.message)));

updateAccountUi();
renderCart();
loadProducts().catch((error) => showToast(error.message));
