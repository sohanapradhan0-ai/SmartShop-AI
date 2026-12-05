
const $ = (id) => document.getElementById(id);

// ==================================================
// API CONNECTION
// ==================================================

async function api(url, options = {}) {
    const response = await fetch(url, {
        ...options,
        headers: {
            ...(options.body ? { "Content-Type": "application/json" } : {}),
            ...(options.headers || {})
        },
        credentials: "same-origin",
        cache: "no-store"
    });

    let data = {};

    try {
        data = await response.json();
    } catch {
        data = {};
    }

    if (!response.ok) {
        const error = new Error(
            data.error || data.message || `Request failed (${response.status})`
        );
        error.status = response.status;
        throw error;
    }

    return data;
}

// ==================================================
// LOGIN STATUS
// ==================================================

async function checkLogin() {
    try {
        return await api("/api/me");
    } catch (error) {
        if (error.status === 401 ||
            error.message.toLowerCase().includes("login")) {
            return { logged_in: false };
        }

        throw error;
    }
}

// ==================================================
// LOGOUT
// ==================================================

async function logout() {
    const buttons = document.querySelectorAll("#logoutButton");
    buttons.forEach(button => button.disabled = true);

    try {
        await api("/api/logout", { method: "POST" });
        window.location.replace("/login");
    } catch (error) {
        console.error("Logout error:", error);
        buttons.forEach(button => button.disabled = false);
        notify("Logout nahi ho paya. Flask server check karein.");
    }
}

// ==================================================
// NOTIFICATIONS
// ==================================================

function notify(message) {
    const element = $("message");

    if (element) {
        element.textContent = message;
    } else {
        console.log(message);
    }
}

// ==================================================
// NAVIGATION
// ==================================================

function showPage(pageId) {
    ["registerPage", "loginPage", "storePage"].forEach(id => {
        const page = $(id);
        if (page) page.hidden = id !== pageId;
    });

    ["message", "registerMessage", "loginMessage"].forEach(id => {
        if ($(id)) $(id).textContent = "";
    });

    window.scrollTo({ top: 0, behavior: "smooth" });
}

function showSection(id) {
    const section = $(id);
    if (!section) return;

    section.scrollIntoView({ behavior: "smooth" });

    if (id === "shop") loadProducts();
    if (id === "cart") loadCart();
}

// ==================================================
// HELPERS
// ==================================================

function money(value) {
    const amount = Number(value);
    return "₹" + (Number.isFinite(amount) ? amount : 0).toFixed(2);
}

function normalize(value) {
    return String(value ?? "").trim().toLowerCase();
}

function openProductDetails(productId) {
    if (!productId) {
        notify("Product ID nahi mila.");
        return;
    }

    window.location.href = `/product/${encodeURIComponent(productId)}`;
}

// ==================================================
// NORMALIZE PRODUCT FEATURES
// Supports JSON arrays, JSON strings and comma-separated text
// ==================================================

function getProductFeatures(product) {
    let features = product.features ?? product.product_features ?? [];

    if (typeof features === "string") {
        try {
            features = JSON.parse(features);
        } catch {
            features = features
                .split(/[,;\n]/)
                .map(item => item.trim())
                .filter(Boolean);
        }
    }

    if (!Array.isArray(features)) {
        return [];
    }

    return features
        .map(feature => {
            if (typeof feature === "string") return feature.trim();

            if (feature && typeof feature === "object") {
                return String(
                    feature.name ?? feature.feature ?? feature.value ?? ""
                ).trim();
            }

            return "";
        })
        .filter(Boolean);
}

// ==================================================
// PRODUCT IMAGE
// ==================================================

function setProductImage(img, product) {
    const imagePath = String(product.image_url || "").trim();

    img.className = "product-image";
    img.alt = product.name || "Product image";
    img.loading = "lazy";

    img.src = imagePath || "/static/images/no-image.png";

    img.onerror = function () {
        img.onerror = null;
        img.src = "https://placehold.co/300x220?text=Image+Not+Available";
    };

    img.style.cursor = "pointer";
    img.addEventListener("click", () => openProductDetails(product.id));
}

// ==================================================
// BUTTON HELPER
// ==================================================

function createButton(text, className, onClick) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = text;

    if (className) button.className = className;
    if (onClick) button.addEventListener("click", onClick);

    return button;
}

// ==================================================
// PRODUCT CARD
// ==================================================

function productCard(product, recommendation = false) {
    const card = document.createElement("article");
    card.className = "product";

    // Recommendation label
    if (recommendation) {
        const label = document.createElement("p");
        label.className = "recommendation-label";
        label.textContent = "✨ Recommended for You";
        card.appendChild(label);
    }

    // Image
    const image = document.createElement("img");
    setProductImage(image, product);

    // Name
    const name = document.createElement("h3");
    name.textContent = product.name || "Unnamed Product";
    name.style.cursor = "pointer";
    name.addEventListener("click", () => openProductDetails(product.id));

    // Category
    const category = document.createElement("p");
    category.className = "product-category";
    category.textContent = product.category || "General";

    // Description
    const description = document.createElement("p");
    description.className = "product-description";
    description.textContent = product.description || "No description available.";

    // Price
    const price = document.createElement("p");
    price.className = "price";
    price.textContent = money(product.price);

    // Stock
    const stockCount = Number(product.stock ?? 0);
    const stock = document.createElement("p");
    stock.className = "product-stock";
    stock.textContent = stockCount > 0
        ? `In stock: ${stockCount}`
        : "Out of stock";

    if (stockCount <= 0) {
        stock.classList.add("out-of-stock");
    }

    // Product features
    const features = getProductFeatures(product);

    const featureSection = document.createElement("div");
    featureSection.className = "product-features";

    const featureHeading = document.createElement("h4");
    featureHeading.textContent = "Product Features";
    featureSection.appendChild(featureHeading);

    if (features.length > 0) {
        const featureList = document.createElement("ul");
        featureList.className = "feature-list";

        features.forEach(feature => {
            const item = document.createElement("li");
            item.textContent = `✓ ${feature}`;
            featureList.appendChild(item);
        });

        featureSection.appendChild(featureList);
    } else {
        const noFeatures = document.createElement("p");
        noFeatures.className = "no-features";
        noFeatures.textContent = "Features not added yet.";
        featureSection.appendChild(noFeatures);
    }

    // Actions
    const actions = document.createElement("div");
    actions.className = "actions";

    const viewButton = createButton(
        "View Details",
        "secondary",
        () => openProductDetails(product.id)
    );

    // Wishlist Button
    const wishlistButton = createButton(
    wishlistProductIds.has(Number(product.id))
        ? "♥ Wishlisted"
        : "♡ Wishlist",
    "secondary",
    () => toggleWishlist(product, wishlistButton)
    );

    // PRODUCT COMPARE BUTTON
    const compareButton = createButton(
        "⚖ Compare",
        "secondary",
        () => addToCompare(product)
    );

    const addButton = createButton("Add to Cart", "", async () => {
        addButton.disabled = true;

        try {
            const result = await api("/api/cart", {
                method: "POST",
                body: JSON.stringify({
                    product_id: product.id,
                    quantity: 1
                })
            });

            notify(result.message || "Product added to cart!");
            await loadCart();
        } catch (error) {
            notify(error.message || "Product cart mein add nahi hua.");
        } finally {
            addButton.disabled = Number(product.stock ?? 0) <= 0;
        }
    });

    addButton.disabled = stockCount <= 0;

    actions.append(
        viewButton,
        wishlistButton,
        compareButton,
        addButton
    );

    card.append(
        image,
        name,
        category,
        description,
        price,
        stock,
        featureSection,
        actions
    );

    return card;
}

// ==================================================
// WISHLIST STATE
// ==================================================

let wishlistProductIds = new Set();

async function loadWishlistIds() {
    const result = await api("/api/wishlist");

    const products = Array.isArray(result.products)
        ? result.products
        : [];

    wishlistProductIds = new Set(
        products.map(product => Number(product.id))
    );
}


// ==================================================
// TOGGLE WISHLIST
// ==================================================

async function toggleWishlist(product, button) {

    const productId = Number(product.id);

    button.disabled = true;

    try {

        if (wishlistProductIds.has(productId)) {

            await api(`/api/wishlist/${productId}`, {
                method: "DELETE"
            });

            wishlistProductIds.delete(productId);

            notify("Product removed from Wishlist.");

            if ($("wishlistProducts")) {
                await initWishlistPage();
            }

        } else {

            await api("/api/wishlist", {
                method: "POST",
                body: JSON.stringify({
                    product_id: productId
                })
            });

            wishlistProductIds.add(productId);

            notify("❤️ Product added to Wishlist!");
        }

        button.textContent = wishlistProductIds.has(productId)
            ? "♥ Wishlisted"
            : "♡ Wishlist";

    } catch (error) {

        notify(error.message || "Wishlist update nahi hui.");

    } finally {

        button.disabled = false;
    }
}

// ==================================================
// CATEGORY FILTER
// ==================================================

let selectedCategory = "all";

const categoryKeywords = {
    fashion: [
        "fashion", "clothing", "shirt", "t-shirt", "dress",
        "shoes", "footwear", "apparel", "accessories",
        "backpack", "bags", "jewellery", "sunglasses"
    ],

    mobiles: [
        "mobile", "mobiles", "smartphone", "smartphones",
        "iphone", "samsung", "redmi", "oneplus", "phone"
    ],

    electronics: [
        "electronics", "headphones", "speaker", "bluetooth",
        "laptop", "computer", "tablet", "camera", "monitor",
        "keyboard", "mouse", "smartwatch", "smart watch"
    ],

    beauty: [
        "beauty", "skincare", "skin care", "makeup", "cosmetics",
        "lipstick", "perfume", "fragrance", "cream", "serum",
        "cleanser", "moisturizer", "shampoo", "lotion"
    ],

    home: [
        "home", "furniture", "decoration", "kitchen",
        "lighting", "sofa", "table", "chair", "storage"
    ]
};

function matchesCategory(product, category) {
    if (category === "all") return true;

    const productCategory = normalize(product.category);
    const name = normalize(product.name);
    const description = normalize(product.description);

    // Match explicit database categories first.
    const exactCategoryMap = {
        fashion: ["fashion", "accessories", "clothing", "footwear"],
        mobiles: ["mobile", "mobiles", "smartphone", "smartphones"],
        electronics: ["electronics", "electronic"],
        beauty: ["beauty", "skincare", "cosmetics"],
        home: ["home", "furniture", "home & kitchen"]
    };

    if ((exactCategoryMap[category] || []).includes(productCategory)) {
        return true;
    }

    // Search name/category/description for related keywords.
    const text = `${productCategory} ${name} ${description}`;

    return (categoryKeywords[category] || []).some(keyword =>
        text.includes(keyword)
    );
}

function selectCategory(category) {
    const allowed = ["all", "fashion", "mobiles", "electronics", "beauty", "home"];

    selectedCategory = allowed.includes(category) ? category : "all";

    document.querySelectorAll(".category-menu button").forEach(button => {
        const isActive = normalize(button.dataset.category) === selectedCategory;

        button.classList.toggle("active", isActive);
        button.setAttribute("aria-pressed", String(isActive));
    });

    const search = $("searchInput");
    loadProducts(search ? search.value.trim() : "", selectedCategory);
}

// ==================================================
// LOAD PRODUCTS
// ==================================================

async function loadProducts(search = "", category = selectedCategory) {
    const container = $("products");
    if (!container) return;

    const status = $("status");

    try {
        if (status) status.textContent = "Loading products...";

        const query = new URLSearchParams();

        if (search.trim()) query.set("search", search.trim());

        const url = query.toString()
            ? `/api/products?${query.toString()}`
            : "/api/products";

        const result = await api(url);

        // Supports either a raw array or { products: [...] }.
        const products = Array.isArray(result)
            ? result
            : Array.isArray(result.products)
                ? result.products
                : [];

        const searchText = normalize(search);

        const filtered = products.filter(product => {
            const featuresText = getProductFeatures(product).join(" ");

            const searchableText = normalize([
                product.name,
                product.category,
                product.description,
                featuresText
            ].join(" "));

            const matchesSearch =
                !searchText || searchableText.includes(searchText);

            return matchesSearch && matchesCategory(product, category);
        });

        container.replaceChildren();

        if (filtered.length === 0) {
            const empty = document.createElement("p");
            empty.textContent = "Is search ya category mein products nahi mile.";
            container.appendChild(empty);
        } else {
            filtered.forEach(product => {
                container.appendChild(productCard(product));
            });
        }

        if (status) {
            status.textContent = `${filtered.length} product(s) found`;
        }
    } catch (error) {
        console.error("Load products error:", error);

        container.replaceChildren();

        const message = document.createElement("p");
        message.textContent = "Products load nahi ho paaye. Server check karein.";
        container.appendChild(message);

        if (status) status.textContent = error.message;
    }
}

// ==================================================
// AI RECOMMENDATIONS
// ==================================================

async function loadRecommendations() {
    const container = $("recommendations");
    if (!container) return;

    container.replaceChildren();

    const loading = document.createElement("p");
    loading.textContent = "Loading recommendations...";
    container.appendChild(loading);

    try {
        const result = await api("/api/recommendations");

        const products = Array.isArray(result)
            ? result
            : Array.isArray(result.products)
                ? result.products
                : [];

        container.replaceChildren();

        if (products.length === 0) {
            container.textContent =
                "Abhi recommendations available nahi hain.";
            return;
        }

        products.forEach(product => {
            container.appendChild(productCard(product, true));
        });
    } catch (error) {
        console.error("Recommendations error:", error);
        container.textContent = "Recommendations load nahi ho paaye.";
    }
}

// ==================================================
// RECENTLY VIEWED
// ==================================================

async function loadRecentlyViewed() {
    const container = $("recentlyViewed");
    if (!container) return;

    container.replaceChildren();

    const loading = document.createElement("p");
    loading.textContent = "Loading recently viewed products...";
    container.appendChild(loading);

    try {
        const result = await api("/api/recently-viewed");

        const products = Array.isArray(result)
            ? result
            : Array.isArray(result.products)
                ? result.products
                : [];

        container.replaceChildren();

        if (products.length === 0) {
            container.textContent =
                "Abhi koi recently viewed product nahi hai.";
            return;
        }

        products.forEach(product => {
            container.appendChild(productCard(product));
        });
    } catch (error) {
        console.error("Recently viewed error:", error);
        container.textContent =
            "Recently viewed products load nahi ho paaye.";
    }
}

// ==================================================
// CART
// ==================================================

async function loadCart() {
    try {
        const data = await api("/api/cart");
        const container = $("cartItems");

        // The store page may not contain cart-specific elements.
        if (!container) return data;

        container.replaceChildren();

        const items = Array.isArray(data.items) ? data.items : [];

        if (items.length === 0) {
            container.textContent = "Your cart is empty.";
        }

        items.forEach(item => {
            const row = document.createElement("div");
            row.className = "cart-row";

            const details = document.createElement("span");
            details.textContent =
                `${item.name} × ${item.quantity} — ${money(item.subtotal)}`;

            const removeButton = createButton("Remove", "secondary", async () => {
                removeButton.disabled = true;

                try {
                    await api(`/api/cart/${item.product_id}`, {
                        method: "DELETE"
                    });

                    notify("Product removed from cart.");
                    await loadCart();
                } catch (error) {
                    notify(error.message);
                    removeButton.disabled = false;
                }
            });

            row.append(details, removeButton);
            container.appendChild(row);
        });

        if ($("cartTotal")) {
            $("cartTotal").textContent = `Total: ${money(data.total)}`;
        }

        return data;
    } catch (error) {
        console.error("Cart error:", error);
        notify(error.message || "Cart load nahi ho paya.");
        throw error;
    }
}

// ==================================================
// CHECKOUT
// ==================================================

async function checkout() {
    try {
        const result = await api("/api/checkout", {
            method: "POST",
            body: JSON.stringify({})
        });

        notify(
            `Order #${result.order_id} placed successfully. Total: ${money(result.total)}`
        );

        await loadCart();
        await loadOrders();
        await loadProducts();
    } catch (error) {
        notify(error.message || "Checkout nahi ho paya.");
    }
}

// ==================================================
// ORDERS
// ==================================================

async function loadOrders() {
    const container = $("orders");
    if (!container) return;

    try {
        const result = await api("/api/orders");

        const orders = Array.isArray(result)
            ? result
            : Array.isArray(result.orders)
                ? result.orders
                : [];

        container.replaceChildren();

        if (orders.length === 0) {
            container.textContent = "No orders yet.";
            return;
        }

        orders.forEach(order => {
            const row = document.createElement("div");
            row.className = "order-row";

            const date = order.created_at
                ? new Date(order.created_at).toLocaleString()
                : "Date unavailable";

            row.textContent =
                `Order #${order.id} | ${money(order.total)} | ` +
                `${order.status || "Processing"} | ${date}`;

            container.appendChild(row);
        });
    } catch (error) {
        console.error("Orders error:", error);
        notify(error.message || "Orders load nahi ho paaye.");
    }
}

// ==================================================
// REGISTER FORM
// ==================================================

if ($("registerForm")) {
    $("registerForm").addEventListener("submit", async event => {
        event.preventDefault();

        const form = new FormData(event.currentTarget);
        const message = $("registerMessage");

        if (message) message.textContent = "";

        try {
            await api("/api/register", {
                method: "POST",
                body: JSON.stringify({
                    name: form.get("name") || ($("name")?.value ?? ""),
                    email: form.get("email") || ($("email")?.value ?? ""),
                    password: form.get("password") || ($("password")?.value ?? "")
                })
            });

            window.location.href = "/login";
        } catch (error) {
            if (message) {
                message.textContent = error.message;
            } else {
                notify(error.message);
            }
        }
    });
}

// ==================================================
// LOGIN FORM
// ==================================================

if ($("loginForm")) {
    $("loginForm").addEventListener("submit", async event => {
        event.preventDefault();

        const form = new FormData(event.currentTarget);
        const message = $("loginMessage");

        if (message) message.textContent = "";

        try {
            await api("/api/login", {
                method: "POST",
                body: JSON.stringify({
                    email: form.get("email") || ($("email")?.value ?? ""),
                    password: form.get("password") || ($("password")?.value ?? "")
                })
            });

            window.location.href = "/";
        } catch (error) {
            if (message) {
                message.textContent = error.message;
            } else {
                notify(error.message);
            }
        }
    });
}

// ==================================================
// SEARCH
// ==================================================

if ($("searchForm")) {
    $("searchForm").addEventListener("submit", event => {
        event.preventDefault();

        const search = $("searchInput");
        loadProducts(search ? search.value.trim() : "", selectedCategory);
    });
}

// Live search while typing, with a small debounce.
if ($("searchInput")) {
    let searchDelay;

    $("searchInput").addEventListener("input", () => {
        clearTimeout(searchDelay);

        searchDelay = setTimeout(() => {
            loadProducts(
                $("searchInput").value.trim(),
                selectedCategory
            );
        }, 300);
    });
}


// ==================================================
// ADVANCED LIVE SEARCH - SMARTSHOP AI
// ==================================================

const searchForm = $("searchForm");
const searchInput = $("searchInput");

let searchDelay = null;
let searchRequestId = 0;
let activeSuggestionIndex = -1;
let currentSuggestions = [];

let searchPanel = null;

if (searchForm && searchInput) {

    // Create floating search panel automatically
    searchPanel = document.createElement("div");
    searchPanel.id = "liveSearchPanel";
    searchPanel.className = "live-search-panel";
    searchPanel.hidden = true;

    searchPanel.setAttribute("role", "listbox");
    searchPanel.setAttribute("aria-label", "Product suggestions");

    searchForm.appendChild(searchPanel);

    searchInput.setAttribute("aria-controls", "liveSearchPanel");
    searchInput.setAttribute("aria-expanded", "false");
    searchInput.setAttribute("aria-autocomplete", "list");

    // Open panel
    function openSearchPanel() {
        searchPanel.hidden = false;
        searchInput.setAttribute("aria-expanded", "true");
    }

    // Close panel
    function closeSearchPanel() {
        searchPanel.hidden = true;
        searchInput.setAttribute("aria-expanded", "false");
        searchInput.removeAttribute("aria-activedescendant");
        activeSuggestionIndex = -1;
    }

    // Show search panel message
    function showSearchMessage(message) {
        searchPanel.replaceChildren();

        const messageElement = document.createElement("div");
        messageElement.className = "search-panel-message";
        messageElement.textContent = message;

        searchPanel.appendChild(messageElement);
        openSearchPanel();
    }

    // Get product search text
    function getSearchableProductText(product) {
        return normalize([
            product.name,
            product.category,
            product.brand,
            product.description,
            getProductFeatures(product).join(" ")
        ].join(" "));
    }

    // Create one suggestion
    function createSearchSuggestion(product, index) {

        const button = document.createElement("button");

        button.type = "button";
        button.className = "live-search-item";
        button.setAttribute("role", "option");
        button.setAttribute("aria-selected", "false");

        button.id = `live-search-option-${index}`;

        const image = document.createElement("img");

        image.className = "live-search-image";
        image.src = product.image_url || "/static/images/no-image.png";
        image.alt = product.name || "Product";
        image.loading = "lazy";

        image.onerror = function () {
            this.onerror = null;
            this.src = "https://placehold.co/100x100?text=Product";
        };

        const details = document.createElement("span");
        details.className = "live-search-details";

        const name = document.createElement("strong");
        name.className = "live-search-name";
        name.textContent = product.name || "Unnamed Product";

        const category = document.createElement("small");
        category.className = "live-search-category";
        category.textContent = product.category || "General";

        details.append(name, category);

        const price = document.createElement("strong");
        price.className = "live-search-price";
        price.textContent = money(product.price);

        button.append(image, details, price);

        button.addEventListener("click", () => {
            openProductDetails(product.id);
        });

        return button;
    }

    // Display suggestions
    function renderSearchSuggestions(products) {

        searchPanel.replaceChildren();

        currentSuggestions = products;
        activeSuggestionIndex = -1;

        if (!products.length) {
            showSearchMessage("😕 No matching products found.");
            return;
        }

        const heading = document.createElement("div");
        heading.className = "search-panel-heading";
        heading.textContent = `${products.length} matching product(s)`;

        searchPanel.appendChild(heading);

        products.slice(0, 8).forEach((product, index) => {
            searchPanel.appendChild(
                createSearchSuggestion(product, index)
            );
        });

        openSearchPanel();
    }

    // Search products while typing
    async function getLiveSuggestions(searchText) {

        const requestId = ++searchRequestId;

        if (!searchText) {
            currentSuggestions = [];
            showSearchMessage("⌕ Start typing to discover products...");
            return;
        }

        if (searchText.length < 1) return;

        showSearchMessage("Searching products...");

        try {

            const query = new URLSearchParams();
            query.set("search", searchText);

            const result = await api(
                `/api/products?${query.toString()}`
            );

            // Ignore older requests
            if (requestId !== searchRequestId) return;

            const products = Array.isArray(result)
                ? result
                : Array.isArray(result.products)
                    ? result.products
                    : [];

            const searchTextNormalized = normalize(searchText);

            const filtered = products.filter(product => {

                const matchesText =
                    getSearchableProductText(product)
                        .includes(searchTextNormalized);

                return matchesText &&
                    matchesCategory(product, selectedCategory);
            });

            renderSearchSuggestions(filtered);

        } catch (error) {

            if (requestId !== searchRequestId) return;

            console.error("Live search error:", error);

            showSearchMessage("Unable to search products. Please try again.");

        }
    }

    // Open panel when search is clicked
    searchInput.addEventListener("focus", () => {

        const searchText = searchInput.value.trim();

        if (!searchText) {
            showSearchMessage("⌕ Start typing to discover products...");
        } else {
            openSearchPanel();
            getLiveSuggestions(searchText);
        }

    });

    // Live search on every keystroke
    searchInput.addEventListener("input", () => {

        clearTimeout(searchDelay);

        const searchText = searchInput.value.trim();

        activeSuggestionIndex = -1;

        if (!searchText) {
            searchRequestId++;
            currentSuggestions = [];
            showSearchMessage("⌕ Start typing to discover products...");
            loadProducts("", selectedCategory);
            return;
        }

        openSearchPanel();

        searchDelay = setTimeout(() => {
            getLiveSuggestions(searchText);
        }, 250);

        // Update main product listing also
        loadProducts(searchText, selectedCategory);

    });

    // Keyboard navigation
    searchInput.addEventListener("keydown", event => {

        const options = searchPanel.querySelectorAll(".live-search-item");

        if (event.key === "ArrowDown" && !searchPanel.hidden) {

            if (!options.length) return;

            event.preventDefault();

            activeSuggestionIndex =
                (activeSuggestionIndex + 1) % options.length;

            updateActiveSuggestion(options);

        }

        else if (event.key === "ArrowUp" && !searchPanel.hidden) {

            if (!options.length) return;

            event.preventDefault();

            activeSuggestionIndex =
                activeSuggestionIndex <= 0
                    ? options.length - 1
                    : activeSuggestionIndex - 1;

            updateActiveSuggestion(options);

        }

        else if (event.key === "Enter") {

            if (
                !searchPanel.hidden &&
                activeSuggestionIndex >= 0 &&
                options[activeSuggestionIndex]
            ) {
                event.preventDefault();
                options[activeSuggestionIndex].click();
            }

        }

        else if (event.key === "Escape") {
            closeSearchPanel();
        }

    });

    function updateActiveSuggestion(options) {

        options.forEach((option, index) => {

            const active = index === activeSuggestionIndex;

            option.classList.toggle("active", active);

            option.setAttribute(
                "aria-selected",
                String(active)
            );

        });

        const activeOption = options[activeSuggestionIndex];

        if (activeOption) {
            searchInput.setAttribute(
                "aria-activedescendant",
                activeOption.id
            );

            activeOption.scrollIntoView({
                block: "nearest"
            });
        }

    }

    // Search form submit
    searchForm.addEventListener("submit", event => {

        event.preventDefault();

        clearTimeout(searchDelay);

        const searchText = searchInput.value.trim();

        closeSearchPanel();

        loadProducts(searchText, selectedCategory);

        const shop = $("shop");

        if (shop) {
            shop.scrollIntoView({
                behavior: "smooth"
            });
        }

    });

    // Close panel when clicking outside
    document.addEventListener("click", event => {

        if (!searchForm.contains(event.target)) {
            closeSearchPanel();
        }

    });

}


// ==================================================
// INITIALIZE STORE
// ==================================================

async function init() {
    if (!$("products")) return;

    try {
        const user = await checkLogin();

        if (!user.logged_in) {
            window.location.replace("/login");
            return;
        }

        if ($("status")) {
            $("status").textContent =
                `Welcome${user.name ? ", " + user.name : ""}! Loading products...`;
        }

        await loadProducts();
        await Promise.allSettled([
            loadRecommendations(),
            loadRecentlyViewed()
        ]);
    } catch (error) {
        console.error("Store initialization error:", error);
        notify("Store load karne mein error: " + error.message);
    }
}

init();

// ==================================================
// WISHLIST PAGE
// ==================================================

async function initWishlistPage() {

    const container = $("wishlistProducts");

    if (!container) return;

    container.textContent = "Loading Wishlist...";

    try {

        const result = await api("/api/wishlist");

        const products = Array.isArray(result.products)
            ? result.products
            : [];

        wishlistProductIds = new Set(
            products.map(product => Number(product.id))
        );

        container.replaceChildren();

        if (products.length === 0) {

            container.textContent =
                "Your Wishlist is empty. Add your favourite products!";

            return;
        }

        products.forEach(product => {

            container.appendChild(
                productCard(product)
            );

        });

    } catch (error) {

        console.error("Wishlist error:", error);

        container.textContent =
            "Wishlist load nahi ho payi. Please try again.";
    }
}

initWishlistPage();

// ==================================================
// PRODUCT COMPARISON
// ==================================================

function addToCompare(product) {
    let compareProducts = [];

    try {
        compareProducts = JSON.parse(
            localStorage.getItem("smartshop_compare") || "[]"
        );
    } catch {
        compareProducts = [];
    }

    const productId = Number(product.id);

    if (compareProducts.some(item => Number(item.id) === productId)) {
        notify("This product is already in comparison.");
        return;
    }

    if (compareProducts.length >= 4) {
        notify("You can compare maximum 4 products.");
        return;
    }

    compareProducts.push(product);

    localStorage.setItem(
        "smartshop_compare",
        JSON.stringify(compareProducts)
    );

    notify("Product added to comparison!");

    // Optional: open comparison page after adding
    // window.location.href = "/compare";
}