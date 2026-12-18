// Meds Pharmacy Platform - Main Application Controller
let appState = {
  activeTab: 'dashboard',
  authMode: 'login',
  medicines: [],
  batches: [],
  replenishment: [],
  replenishmentError: null,
  smsConfigured: false,
  outlets: [],
  warehouses: [],
  customers: [],
  sales: [],
  orders: [],
  ordersError: null,
  refreshPromise: null,
  lastRefreshAt: 0,
  demandPredictionTimer: null,
  lastDemandPredictionAt: 0,
  lowStockKeys: new Set(),
  posCart: [],
  pharmacistOrderCart: [],
  adminOrderCart: [],
  revenueChart: null,
  outletChart: null,
  topMedsChart: null
};

const ROLE_TABS = {
  admin: ['dashboard', 'pos', 'inventory', 'outlets', 'reports', 'ai-hub', 'orders'],
  warehouse: ['dashboard'],
  pharmacist: ['dashboard', 'pos', 'inventory', 'reports', 'ai-hub']
};

// ==================== INITIALIZATION ====================
document.addEventListener('DOMContentLoaded', async () => {
  setupNavigation();
  initAuthState();
  renderChatSuggestions();
  startAutomaticDemandPrediction();
  await checkBackendHealth();
  await loadPublicOutlets();
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible' && Date.now() - appState.lastRefreshAt > 30000) {
      refreshAllData();
    }
  });
  window.setInterval(() => {
    if (document.visibilityState === 'visible' && authToken) refreshAllData();
  }, 60000);
});

async function loadPublicOutlets() {
  const select = document.getElementById('authOutletSelect');
  if (!select) return;
  
  const res = await apiCall('/outlet/public-list');
  if (res.success && Array.isArray(res.data) && res.data.length > 0) {
    select.innerHTML = `<option value="all">🏢 All Outlets </option>` + 
      res.data.map(o => `<option value="${o.id}">${o.name} (${o.location})</option>`).join('');
  } else {
    select.innerHTML = `<option value="all">🏢 All Outlets </option>
      <option value="1">Store A - MedixCare Main Branch</option>
      <option value="2">Store B - MedixCare Bopal Branch</option>`;
  }
}

function setupNavigation() {
  const navItems = document.querySelectorAll('.nav-item');
  navItems.forEach(item => {
    item.addEventListener('click', () => {
      const targetTab = item.getAttribute('data-tab');
      switchTab(targetTab);
    });
  });
}

function switchTab(tabId) {
  const allowedTabs = currentUser ? ROLE_TABS[currentUser.role] || [] : [];
  if (!allowedTabs.includes(tabId)) return;
  appState.activeTab = tabId;
  
  // Update sidebar active state
  document.querySelectorAll('.nav-item').forEach(btn => {
    btn.classList.toggle('active', btn.getAttribute('data-tab') === tabId);
  });

  // Update tab pane active state
  document.querySelectorAll('.tab-pane').forEach(pane => {
    pane.classList.toggle('active', pane.id === `tab-${tabId}`);
  });

  // Re-render tab specific views
  if (tabId === 'dashboard') renderDashboard();
  if (tabId === 'pos') renderPOSView();
  if (tabId === 'inventory') renderInventoryView();
  if (tabId === 'outlets') renderOutletsView();
  if (tabId === 'reports') renderReportsView();
  if (tabId === 'ai-hub') renderAIHubView();
  if (tabId === 'orders') renderAdminOrdersView();
}

function showSubTab(subTabId, btnEl) {
  document.querySelectorAll('.sub-tab-btn').forEach(b => b.classList.remove('active'));
  btnEl.classList.add('active');

  document.querySelectorAll('.subtab-pane').forEach(pane => {
    pane.classList.toggle('active', pane.id === `subtab-${subTabId}`);
  });
}

// ==================== AUTHENTICATION & UI GATE ====================
function initAuthState() {
  const logoutBtn = document.getElementById('logoutBtn');
  if (logoutBtn) logoutBtn.addEventListener('click', logoutUser);

  const authTabLogin = document.getElementById('authTabLogin');
  if (authTabLogin) {
    authTabLogin.addEventListener('click', () => toggleAuthMode('login'));
  }

  const authTabRegister = document.getElementById('authTabRegister');
  if (authTabRegister) {
    authTabRegister.addEventListener('click', () => toggleAuthMode('register'));
  }

  const outletSelect = document.getElementById('currentOutletSelect');
  if (outletSelect) {
    outletSelect.addEventListener('change', () => {
      localStorage.setItem('meds_active_outlet', outletSelect.value);
      refreshAllData();
    });
  }

  updateAuthGateUI();
}


function updateAuthGateUI() {
  const landingScreen = document.getElementById('authLandingScreen');
  const mainWrapper = document.getElementById('mainAppWrapper');
  const avatar = document.getElementById('userAvatar');
  const nameDisp = document.getElementById('userNameDisplay');
  const roleDisp = document.getElementById('userRoleDisplay');
  const outletSelect = document.getElementById('currentOutletSelect');
  const role = currentUser ? currentUser.role : 'admin';
  const allowedTabs = ROLE_TABS[role] || [];

  if (currentUser && authToken) {
    if (landingScreen) landingScreen.classList.add('hidden');
    if (mainWrapper) mainWrapper.classList.remove('hidden');

    document.querySelectorAll('.nav-item').forEach(item => {
      item.classList.toggle('hidden', !allowedTabs.includes(item.getAttribute('data-tab')));
    });
    const dashboardNav = document.querySelector('.nav-item[data-tab="dashboard"]');
    if (dashboardNav) {
      const dashboardLabels = {
        admin: ['📊', 'Operations Dashboard'],
        warehouse: ['📦', 'Supply Dashboard'],
        pharmacist: ['💊', 'Pharmacy Dashboard']
      };
      const label = dashboardLabels[role] || dashboardLabels.admin;
      dashboardNav.innerHTML = `<span class="nav-icon">${label[0]}</span> ${label[1]}`;
    }
    const reportsNav = document.querySelector('.nav-item[data-tab="reports"]');
    if (reportsNav) reportsNav.innerHTML = role === 'pharmacist'
      ? '<span class="nav-icon">📈</span> Billing & Sales Analysis'
      : '<span class="nav-icon">📈</span> Executive Reports';
    const aiNav = document.querySelector('.nav-item[data-tab="ai-hub"]');
    if (aiNav) aiNav.innerHTML = role === 'pharmacist'
      ? '<span class="nav-icon">🤖</span> AI Sales Forecast'
      : '<span class="nav-icon">🤖</span> AI-BOS Intelligence Hub';
    const outletSelector = document.querySelector('.outlet-selector-wrapper');
    if (outletSelector) outletSelector.classList.toggle('hidden', role === 'warehouse');
    document.getElementById('standardDashboard').classList.toggle('hidden', role !== 'admin');
    document.getElementById('warehouseDashboard').classList.toggle('hidden', role !== 'warehouse');
    document.getElementById('pharmacistDashboard').classList.toggle('hidden', role !== 'pharmacist');
    const aiChatCard = document.getElementById('aiChatCard');
    const aiAnomalyCard = document.getElementById('aiAnomalyCard');
    const aiReplenishmentPanel = document.getElementById('aiReplenishmentPanel');
    const aiHubTitle = document.getElementById('aiHubTitle');
    const aiHubDescription = document.getElementById('aiHubDescription');
    if (aiChatCard) aiChatCard.classList.toggle('hidden', role === 'pharmacist');
    if (aiAnomalyCard) aiAnomalyCard.classList.toggle('hidden', role === 'pharmacist');
    if (aiReplenishmentPanel) aiReplenishmentPanel.classList.toggle('hidden', role === 'pharmacist');
    if (aiHubTitle) aiHubTitle.innerText = role === 'pharmacist'
      ? 'AI Sales Demand Forecast'
      : 'AI-BOS Intelligence Hub';
    if (aiHubDescription) aiHubDescription.innerText = role === 'pharmacist'
      ? 'Use recent sales history to predict medicine demand.'
      : 'Demand forecasting, fraud & anomaly detection, and conversational AI assistant.';
    appState.activeTab = 'dashboard';
    document.querySelectorAll('.nav-item').forEach(item => {
      item.classList.toggle('active', item.getAttribute('data-tab') === 'dashboard');
    });
    document.querySelectorAll('.tab-pane').forEach(pane => {
      pane.classList.toggle('active', pane.id === 'tab-dashboard');
    });
    
    if (avatar) avatar.innerText = currentUser.username.charAt(0).toUpperCase();
    if (nameDisp) nameDisp.innerText = currentUser.username;
    
    const outletLabel = currentUser.outlet_name ? ` • ${currentUser.outlet_name}` : '';
    if (roleDisp) roleDisp.innerText = `${currentUser.role || 'admin'}${outletLabel}`;

    // Update active store selector permissions
    if (outletSelect) {
      if (currentUser.role !== 'admin' && currentUser.outlet_id) {
        outletSelect.disabled = true;
      } else {
        outletSelect.disabled = false;
      }
    }
    
    // Refresh live data after unlocking portal
    refreshAllData();
  } else {
    if (landingScreen) landingScreen.classList.remove('hidden');
    if (mainWrapper) mainWrapper.classList.add('hidden');
  }
}

function setAuthError(msg) {
  const errContainer = document.getElementById('authErrorMessage');
  const errText = document.getElementById('authErrorText');
  if (errContainer && errText) {
    if (msg) {
      errText.innerText = msg;
      errContainer.classList.remove('hidden');
    } else {
      errText.innerText = '';
      errContainer.classList.add('hidden');
    }
  }
}

function toggleAuthMode(mode) {
  setAuthError(null);
  appState.authMode = mode;
  document.getElementById('authTabLogin').classList.toggle('active', mode === 'login');
  document.getElementById('authTabRegister').classList.toggle('active', mode === 'register');
  document.getElementById('authRoleGroup').classList.toggle('hidden', mode === 'login');
  document.getElementById('authOutletGroup').classList.toggle('hidden', mode === 'login');
  document.getElementById('authPassword').setAttribute('autocomplete', mode === 'login' ? 'current-password' : 'new-password');
  if (mode === 'register') loadRegistrationOptions();
  
  document.getElementById('authSubmitBtn').innerText = mode === 'login' ? '🚀 Enter Meds Operations Portal' : '✨ Register New Account';
}

async function handleAuthSubmit(event) {
  if (event) event.preventDefault();
  setAuthError(null);
  
  const submitBtn = document.getElementById('authSubmitBtn');
  if (submitBtn && submitBtn.disabled) return;
  
  const usernameInput = document.getElementById('authUsername');
  const passwordInput = document.getElementById('authPassword');
  
  const username = usernameInput ? usernameInput.value.trim() : '';
  const password = passwordInput ? passwordInput.value.trim() : '';
  const role = document.getElementById('authRole').value;

  if (!username || !password) {
    const errMsg = 'Please enter both username and password';
    setAuthError(errMsg);
    showToast(errMsg, 'error');
    return;
  }

  const originalBtnText = submitBtn ? submitBtn.innerText : '';
  if (submitBtn) {
    submitBtn.innerText = '⏳ Authenticating...';
    submitBtn.disabled = true;
  }

  try {
    if (appState.authMode === 'register') {
      const selectedOutlet = document.getElementById('authOutletSelect').value;
      const outlet_id = selectedOutlet ? Number(selectedOutlet) : null;
      if (!outlet_id) {
        setAuthError('Please select your outlet branch');
        return;
      }
      const res = await apiCall('/auth/register', 'POST', { username, password, role, outlet_id });
      if (res.success) {
        showToast('Pharmacy account created. Signing you in...', 'success');
        const loginRes = await apiCall('/auth/login', 'POST', { username, password, outlet_id });
        if (loginRes.success && loginRes.data.token) {
          authToken = loginRes.data.token;
          currentUser = loginRes.data.user || { username, role, outlet_id };
          localStorage.setItem('meds_jwt_token', authToken);
          localStorage.setItem('meds_user_info', JSON.stringify(currentUser));
          updateAuthGateUI();
          showToast(`Welcome to AI-BOS, ${currentUser.username}!`, 'success');
        } else {
          toggleAuthMode('login');
        }
      } else {
        const errMsg = res.error || 'Registration failed. Try a different username.';
        setAuthError(errMsg);
        showToast(errMsg, 'error');
      }
    } else {
      const res = await apiCall('/auth/login', 'POST', { username, password });
      if (res.success && res.data.token) {
        authToken = res.data.token;
        currentUser = res.data.user || { username, role: 'admin' };
        
        localStorage.setItem('meds_jwt_token', authToken);
        localStorage.setItem('meds_user_info', JSON.stringify(currentUser));
        
        updateAuthGateUI();
        showToast(`Welcome back to Meds Operations, ${currentUser.username}!`, 'success');
      } else {
        const errMsg = res.error || 'Login failed. Please check credentials.';
        setAuthError(errMsg);
        showToast(errMsg, 'error');
      }
    }
  } finally {
    if (submitBtn) {
      submitBtn.innerText = originalBtnText || (appState.authMode === 'login' ? '🚀 Enter Meds Operations Portal' : '✨ Register New Account');
      submitBtn.disabled = false;
    }
  }
}

async function loadRegistrationOptions() {
  const outletSelect = document.getElementById('authOutletSelect');
  const roleSelect = document.getElementById('authRole');
  if (!outletSelect || !roleSelect) return;

  outletSelect.innerHTML = '<option value="">Loading pharmacy branches...</option>';
  const result = await apiCall('/auth/registration-options');
  if (!result.success) {
    outletSelect.innerHTML = '<option value="">Branches are unavailable</option>';
    setAuthError(result.error || 'Could not load pharmacy branches');
    return;
  }

  outletSelect.replaceChildren();
  const branchPlaceholder = document.createElement('option');
  branchPlaceholder.value = '';
  branchPlaceholder.textContent = result.data.outlets.length ? 'Select an outlet branch' : 'No branches are configured';
  outletSelect.appendChild(branchPlaceholder);
  const outletGroup = document.createElement('optgroup');
  outletGroup.label = 'Medical store outlets';
  result.data.outlets.forEach(outlet => {
    const option = document.createElement('option');
    option.value = String(outlet.id);
    option.textContent = outlet.label;
    outletGroup.appendChild(option);
  });
  outletSelect.appendChild(outletGroup);
  const warehouseGroup = document.createElement('optgroup');
  warehouseGroup.label = 'Source warehouses';
  result.data.warehouses.forEach(warehouse => {
    const option = document.createElement('option');
    option.value = String(warehouse.id);
    option.textContent = warehouse.label;
    warehouseGroup.appendChild(option);
  });
  outletSelect.appendChild(warehouseGroup);

  roleSelect.replaceChildren();
  result.data.roles.forEach(role => {
    const option = document.createElement('option');
    option.value = role.value;
    option.textContent = role.label;
    roleSelect.appendChild(option);
  });
}



function logoutUser() {
  authToken = null;
  currentUser = null;
  localStorage.removeItem('meds_jwt_token');
  localStorage.removeItem('meds_user_info');
  updateAuthGateUI();
  showToast('Signed out of Meds Operations Portal', 'info');
}

// ==================== DATA FETCHING (STRICT LIVE DATA) ====================
async function refreshAllData() {
  if (!authToken) return;
  if (appState.refreshPromise) return appState.refreshPromise;

  const refreshButton = document.getElementById('refreshDataBtn');
  if (refreshButton) refreshButton.disabled = true;
  appState.refreshPromise = (async () => {
    const role = currentUser && currentUser.role;
    if (role === 'warehouse') {
      await Promise.all([fetchReplenishment(), fetchOrders()]);
    } else if (role === 'pharmacist') {
      await Promise.all([
        fetchOutlets(), fetchMedicines(), fetchBatches(), fetchCustomers(),
        fetchSalesHistory(), fetchOrders(), fetchWarehouses()
      ]);
      populateDropdowns();
    } else {
      await Promise.all([
        fetchOutlets(), fetchMedicines(), fetchBatches(), fetchCustomers(),
        fetchSalesHistory(), fetchReplenishment(), fetchOrders(), fetchWarehouses()
      ]);
      populateDropdowns();
    }
    appState.lastRefreshAt = Date.now();
    const refreshLabel = document.getElementById('lastRefreshDisplay');
    if (refreshLabel) refreshLabel.innerText = `Updated ${new Date(appState.lastRefreshAt).toLocaleTimeString()}`;

    if (appState.activeTab === 'dashboard') renderDashboard();
    if (appState.activeTab === 'pos') renderPOSView();
    if (appState.activeTab === 'inventory') renderInventoryView();
    if (appState.activeTab === 'outlets') renderOutletsView();
    if (appState.activeTab === 'reports') renderReportsView();
    if (appState.activeTab === 'ai-hub') renderAIHubView();
    if (appState.activeTab === 'orders') renderAdminOrdersView();
  })();

  try {
    await appState.refreshPromise;
  } finally {
    appState.refreshPromise = null;
    if (refreshButton) refreshButton.disabled = false;
  }
}

async function fetchOutlets() {
  const res = await apiCall('/outlet/all');
  if (res.success && Array.isArray(res.data)) {
    appState.outlets = res.data;
  } else {
    appState.outlets = [];
  }
}

async function fetchWarehouses() {
  const res = await apiCall('/outlet/warehouses');
  appState.warehouses = res.success && Array.isArray(res.data) ? res.data : [];
}

async function fetchMedicines() {
  const res = await apiCall('/medicine/all');
  if (res.success && Array.isArray(res.data)) {
    appState.medicines = res.data;
  } else {
    appState.medicines = [];
  }
}

async function fetchBatches() {
  const res = await apiCall('/batch/all');
  if (res.success && Array.isArray(res.data)) {
    appState.batches = res.data;
  } else {
    appState.batches = [];
  }
}

async function fetchCustomers() {
  const res = await apiCall('/customer/all');
  if (res.success && Array.isArray(res.data)) {
    appState.customers = res.data;
  } else {
    appState.customers = [];
  }
}

function getActiveOutletParam() {
  const select = document.getElementById('currentOutletSelect');
  if (select && select.value) {
    if (select.value === 'all') return '';
    return `?outlet_id=${select.value}`;
  }
  if (currentUser && currentUser.outlet_id && currentUser.role !== 'admin') {
    return `?outlet_id=${currentUser.outlet_id}`;
  }
  return '';
}

async function fetchSalesHistory() {
  const param = getActiveOutletParam();
  const res = await apiCall(`/sales/all${param}`);
  if (res.success && Array.isArray(res.data)) {
    appState.sales = res.data;
  } else {
    appState.sales = [];
  }
}

async function fetchOrders() {
  const res = await apiCall('/orders');
  if (!res.success || !res.data || !Array.isArray(res.data.orders)) {
    appState.orders = [];
    appState.ordersError = res.error || 'Unable to load order tracking.';
  } else {
    appState.orders = res.data.orders;
    appState.ordersError = null;
    appState.smsConfigured = res.data.sms_configured === true;
  }
  renderOrderViews();
}

async function fetchReplenishment() {
  const adminNotifications = currentUser && currentUser.role === 'admin';
  const res = adminNotifications
    ? await apiCall('/ai/low-stock-notifications', 'POST', {})
    : await apiCall('/ai/replenishment');
  const alerts = adminNotifications ? res.data && res.data.alerts : res.data;
  if (!res.success || !Array.isArray(alerts)) {
    appState.replenishment = [];
    appState.replenishmentError = res.error || 'Unable to load supply recommendations.';
    appState.smsConfigured = false;
    if (currentUser && currentUser.role === 'warehouse') showToast(appState.replenishmentError, 'error');
    return;
  }
  appState.replenishmentError = null;
  appState.smsConfigured = !adminNotifications || res.data.sms_configured === true;
  appState.replenishment = alerts;
  const currentKeys = new Set(appState.replenishment.map(item => `${item.outlet_id}:${item.product_id}`));
  const newlyLow = [...currentKeys].filter(key => !appState.lowStockKeys.has(key));
  if (newlyLow.length) {
    const first = appState.replenishment.find(item => `${item.outlet_id}:${item.product_id}` === newlyLow[0]);
    showToast(newlyLow.length === 1 ? first.message : `${newlyLow.length} medicines are at or below their restock target.`, 'error');
  }
  appState.lowStockKeys = currentKeys;
}

function populateDropdowns() {
  // Outlets select
  const outletSelect = document.getElementById('currentOutletSelect');
  const batchOutletSelect = document.getElementById('batchOutlet');
  
  if (appState.outlets.length === 0) {
    if (outletSelect) outletSelect.innerHTML = `<option value="all">🏢 All Outlets (Global View)</option>`;
    if (batchOutletSelect) batchOutletSelect.innerHTML = `<option value="">No Outlets Available</option>`;
  } else {
    const previousVal = outletSelect && outletSelect.value
      ? outletSelect.value
      : localStorage.getItem('meds_active_outlet');

    const allOpt = (currentUser && currentUser.role === 'admin') ? `<option value="all">🏢 All Outlets (Global View)</option>` : '';
    const opts = allOpt + appState.outlets.map(o => 
      `<option value="${o.id}">${o.name} (${o.location || 'Main'})</option>`
    ).join('');
    const batchOpts = appState.outlets.map(o => 
      `<option value="${o.id}">${o.name} (${o.location || 'Main'})</option>`
    ).join('');

    if (outletSelect) {
      outletSelect.innerHTML = opts;
      if (previousVal && (previousVal === 'all' || appState.outlets.some(o => o.id == previousVal))) {
        outletSelect.value = previousVal;
      } else if (currentUser && currentUser.outlet_id && currentUser.role !== 'admin') {
        outletSelect.value = currentUser.outlet_id;
      } else {
        outletSelect.value = 'all';
      }
      localStorage.setItem('meds_active_outlet', outletSelect.value);
    }
    if (batchOutletSelect) batchOutletSelect.innerHTML = batchOpts;
  }

  // Medicines select for POS & Batch & AI Predict
  const posMedSelect = document.getElementById('posMedicine');
  const batchMedSelect = document.getElementById('batchMedicine');
  const aiPredictMedSelect = document.getElementById('aiPredictMedSelect');
  const pharmacistOrderMedicine = document.getElementById('pharmacistOrderMedicine');
  const adminOrderMedicine = document.getElementById('adminOrderMedicine');

  if (appState.medicines.length === 0) {
    if (posMedSelect) posMedSelect.innerHTML = `<option value="">No Medicines Registered Yet</option>`;
    if (batchMedSelect) batchMedSelect.innerHTML = `<option value="">No Medicines Available</option>`;
    if (aiPredictMedSelect) aiPredictMedSelect.innerHTML = `<option value="">No Medicines Available</option>`;
    if (pharmacistOrderMedicine) pharmacistOrderMedicine.innerHTML = `<option value="">No medicines available</option>`;
    if (adminOrderMedicine) adminOrderMedicine.innerHTML = `<option value="">No medicines available</option>`;
  } else {
    const medOptions = appState.medicines.map(m => 
      `<option value="${m.id}">${m.name} - ₹${m.price.toFixed(2)} (${m.category})</option>`
    ).join('');

    if (posMedSelect) posMedSelect.innerHTML = `<option value="">-- Choose Medicine --</option>` + medOptions;
    if (batchMedSelect) batchMedSelect.innerHTML = medOptions;
    if (aiPredictMedSelect) aiPredictMedSelect.innerHTML = medOptions;
    if (pharmacistOrderMedicine) pharmacistOrderMedicine.innerHTML = `<option value="">-- Choose Medicine --</option>` + medOptions;
    if (adminOrderMedicine) adminOrderMedicine.innerHTML = `<option value="">-- Choose Medicine --</option>` + medOptions;
  }

  const adminOrderOutlet = document.getElementById('adminOrderOutlet');
  const adminOrderSource = document.getElementById('adminOrderSource');
  const pharmacistOrderSource = document.getElementById('pharmacistOrderSource');
  if (adminOrderOutlet) {
    adminOrderOutlet.innerHTML = appState.outlets.length
      ? `<option value="">-- Choose Destination --</option>` + appState.outlets.map(outlet =>
        `<option value="${outlet.id}">${outlet.name} (${outlet.location || 'Main'})</option>`
      ).join('')
      : '<option value="">No outlets available</option>';
  }
  if (adminOrderSource) {
    const warehouses = appState.warehouses;
    adminOrderSource.innerHTML = warehouses.length
      ? `<option value="">-- Choose Source Warehouse --</option>` + warehouses.map(outlet =>
        `<option value="${outlet.id}">${outlet.name} (${outlet.location || 'Main'})</option>`
      ).join('')
      : '<option value="">No warehouse configured</option>';
  }
  if (pharmacistOrderSource) {
    const warehouses = appState.warehouses.filter(warehouse =>
      warehouse.name === 'MedSupply Central' || warehouse.name === 'PharmaHub'
    );
    pharmacistOrderSource.innerHTML = warehouses.length
      ? `<option value="">-- Choose Source Warehouse --</option>` + warehouses.map(outlet =>
        `<option value="${outlet.id}">${outlet.name} (${outlet.location || 'Main'})</option>`
      ).join('')
      : '<option value="">No warehouse configured</option>';
  }

  // Customers select for POS
  const posCustSelect = document.getElementById('posCustomer');
  if (posCustSelect) {
    posCustSelect.innerHTML = `<option value="">Walk-in Customer</option>` + 
      appState.customers.map(c => `<option value="${c.id}">${c.name} (${c.type})</option>`).join('');
  }
  renderOrderCart('pharmacistOrderCart', 'pharmacistOrderCart');
  renderOrderCart('adminOrderCart', 'adminOrderCart');
}

// ==================== DASHBOARD VIEW ====================
async function renderDashboard() {
  if (!authToken) return;
  if (currentUser && currentUser.role === 'warehouse') {
    renderWarehouseDashboard();
    return;
  }
  if (currentUser && currentUser.role === 'pharmacist') {
    renderPharmacistDashboard();
    return;
  }
  const param = getActiveOutletParam();

  // Fetch Revenue
  const revRes = await apiCall(`/report/revenue${param}`);
  const revenue = (revRes.success && revRes.data.total_revenue !== undefined) 
    ? (revRes.data.total_revenue || 0) 
    : calculateTotalRevenueLive();
  document.getElementById('kpiRevenue').innerText = `₹${revenue.toLocaleString('en-IN', { minimumFractionDigits: 2 })}`;

  // Fetch Profit
  const profitRes = await apiCall(`/report/profit${param}`);
  const profit = (profitRes.success && profitRes.data.total_profit !== undefined) 
    ? (profitRes.data.total_profit || 0) 
    : calculateTotalProfitLive();
  document.getElementById('kpiProfit').innerText = `₹${profit.toLocaleString('en-IN', { minimumFractionDigits: 2 })}`;

  // Sales count & medicines count
  document.getElementById('kpiSalesCount').innerText = appState.sales.length;
  document.getElementById('kpiMedicinesCount').innerText = appState.medicines.length;

  // Fast Moving List
  renderFastMovingList();

  // Low stock alerts
  renderDashboardReplenishment();

  // Render Charts
  renderDashboardCharts(revenue, profit);
}

function renderPharmacistDashboard() {
  renderPharmacistOrders();
}

function renderWarehouseDashboard() {
  const suggestions = appState.replenishment;
  const outlets = new Set(suggestions.map(item => item.outlet_id));
  const totalUnits = suggestions.reduce((sum, item) => sum + (item.suggested_reorder || 0), 0);
  const supplyCount = document.getElementById('warehouseSupplyCount');
  const outletCount = document.getElementById('warehouseOutletCount');
  const unitCount = document.getElementById('warehouseUnitCount');
  if (supplyCount) supplyCount.innerText = suggestions.length;
  if (outletCount) outletCount.innerText = outlets.size;
  if (unitCount) unitCount.innerText = totalUnits;

  const container = document.getElementById('warehouseSupplyRecommendations');
  if (!container) return;
  if (appState.replenishmentError) {
    container.innerHTML = `<p class="text-danger p-3">${appState.replenishmentError}</p>`;
    return;
  }
  if (suggestions.length === 0) {
    container.innerHTML = '<p class="text-success p-3">All outlets are stocked to their current targets.</p>';
  } else {
    container.innerHTML = `
      <table class="data-table">
        <thead>
          <tr>
            <th>Destination Outlet</th>
            <th>Location</th>
            <th>Medicine</th>
            <th>Current Stock</th>
            <th>Stock Target</th>
            <th>Recommended Supply</th>
            <th>Basis</th>
          </tr>
        </thead>
        <tbody>
          ${suggestions.map(item => `
            <tr>
              <td><strong>${escapeHtml(item.outlet_name || 'Outlet')}</strong></td>
              <td>${escapeHtml(item.outlet_location || 'Not specified')}</td>
              <td><strong>${escapeHtml(item.medicine)}</strong></td>
              <td>${item.current_stock} units</td>
              <td>${item.target_stock} units</td>
              <td><span class="badge badge-warning">${item.suggested_reorder} units</span></td>
              <td>${item.basis === 'configured_reorder_level' ? 'Configured reorder level' : item.basis === '7_day_demand_estimate' ? `${item.forecast_days || 7}-day demand estimate` : 'Reorder level + demand estimate'}</td>
            </tr>
          `).join('')}
        </tbody>
      </table>
    `;
  }

  renderWarehouseOrders();
}

function escapeHtml(value) {
  return String(value === null || value === undefined ? '' : value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function formatOrderDate(value) {
  if (!value) return 'Not set';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Invalid date' : date.toLocaleString();
}

function toDateTimeLocal(value) {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  date.setMinutes(date.getMinutes() - date.getTimezoneOffset());
  return date.toISOString().slice(0, 16);
}

function renderOrderTracking(order) {
  if (!Array.isArray(order.tracking) || order.tracking.length === 0) return '';
  return `
    <details class="mt-2">
      <summary>Order history (${order.tracking.length})</summary>
      <ul class="mt-2">
        ${order.tracking.map(event => `
          <li>
            <strong>${escapeHtml(event.status_label)}</strong> — ${escapeHtml(event.actor)}
            <span class="text-muted fs-sm">${escapeHtml(formatOrderDate(event.created_at))}</span>
            ${event.message ? `<div>${escapeHtml(event.message)}</div>` : ''}
          </li>
        `).join('')}
      </ul>
    </details>
  `;
}

function renderOrderViews() {
  const role = currentUser && currentUser.role;
  if (role === 'warehouse') renderWarehouseOrders();
  if (role === 'pharmacist') renderPharmacistOrders();
  if (role === 'admin') renderAdminOrdersView();
}

function renderWarehouseOrders() {
  const container = document.getElementById('warehouseOrdersTable');
  if (!container) return;
  if (appState.ordersError) {
    container.innerHTML = `<p class="text-danger p-3">${escapeHtml(appState.ordersError)}</p>`;
    return;
  }
  if (!appState.orders.length) {
    container.innerHTML = '<p class="text-muted p-3">No incoming supply orders yet.</p>';
    return;
  }

  container.innerHTML = appState.orders.map(order => {
    let nextStatus = null;
    let actionLabel = '';
    if (order.status === 'requested' || order.status === 'sent' || order.status === 'processing') {
      nextStatus = 'dispatched';
      actionLabel = 'Mark Dispatched';
    } else if (order.status === 'dispatched') {
      nextStatus = 'arrived';
      actionLabel = 'Mark Arrived';
    }

    return `
      <article class="glass-panel card mt-3">
        <div class="flex-between">
          <h4>Order #${order.id}: ${escapeHtml(order.medicine_name)} × ${order.quantity}</h4>
          <span class="badge ${order.status === 'delivered' ? 'badge-success' : 'badge-primary'}">${escapeHtml(order.status_label)}</span>
        </div>
        <p class="mt-2"><strong>Destination:</strong> ${escapeHtml(order.outlet_name)}${order.outlet_location ? ` — ${escapeHtml(order.outlet_location)}` : ''}</p>
        ${order.source_outlet_name ? `<p><strong>Source warehouse:</strong> ${escapeHtml(order.source_outlet_name)}</p>` : ''}
        <p><strong>From:</strong> ${order.order_type === 'pharmacist_request' ? 'Pharmacist' : 'Admin'} · ${escapeHtml(order.created_by)}</p>
        ${order.message ? `<p><strong>Message:</strong> ${escapeHtml(order.message)}</p>` : ''}
        <p><strong>Estimated delivery:</strong> ${escapeHtml(formatOrderDate(order.estimated_delivery_at))}</p>
        ${order.status === 'arrived' ? '<p class="text-warning">Waiting for Admin to confirm delivery. Outlet stock is not available yet.</p>' : ''}
        ${nextStatus ? `
          <div class="grid-2 mt-3">
            <div class="form-group">
              <label for="orderEta-${order.id}">Estimated delivery time (optional)</label>
              <input id="orderEta-${order.id}" class="form-control" type="datetime-local" value="${escapeHtml(toDateTimeLocal(order.estimated_delivery_at))}">
            </div>
            ${order.status === 'dispatched' ? `
              <div class="grid-2">
                <div class="form-group">
                  <label for="orderBatch-${order.id}">Received batch number *</label>
                  <input id="orderBatch-${order.id}" class="form-control" maxlength="100">
                </div>
                <div class="form-group">
                  <label for="orderExpiry-${order.id}">Expiry date *</label>
                  <input id="orderExpiry-${order.id}" class="form-control" type="date">
                </div>
              </div>
            ` : ''}
          </div>
          <div class="form-group mt-2">
            <label for="orderMessage-${order.id}">Update message</label>
            <input id="orderMessage-${order.id}" class="form-control" maxlength="500" placeholder="Optional update for Admin and pharmacist">
          </div>
          <button type="button" class="btn btn-primary mt-3" onclick="updateSupplyOrderStatus(${order.id}, '${nextStatus}')">${actionLabel}</button>
          ${(order.status === 'requested' || order.status === 'sent') ? `<button type="button" class="btn btn-secondary mt-3" onclick="updateSupplyOrderStatus(${order.id}, 'rejected')">Reject</button>` : ''}
        ` : ''}
        ${renderOrderTracking(order)}
      </article>
    `;
  }).join('');
}

function renderPharmacistOrders() {
  const container = document.getElementById('pharmacistOrdersTable');
  if (!container) return;
  if (appState.ordersError) {
    container.innerHTML = `<p class="text-danger p-3">${escapeHtml(appState.ordersError)}</p>`;
    return;
  }
  if (!appState.orders.length) {
    container.innerHTML = '<p class="text-muted p-3">No order requests yet.</p>';
    return;
  }
  container.innerHTML = appState.orders.map(order => `
    <article class="glass-panel card mt-3">
      <div class="flex-between">
        <strong>Order #${order.id}: ${escapeHtml(order.medicine_name)} × ${order.quantity}</strong>
        <span class="badge ${order.status === 'delivered' ? 'badge-success' : 'badge-primary'}">${escapeHtml(order.status_label)}</span>
      </div>
      <p class="mt-2"><strong>Estimated delivery:</strong> ${escapeHtml(formatOrderDate(order.estimated_delivery_at))}</p>
      ${order.status === 'arrived' ? '<p class="text-warning">Delivery received; waiting for Admin confirmation before stock is added.</p>' : ''}
      ${order.message ? `<p>${escapeHtml(order.message)}</p>` : ''}
      ${renderOrderTracking(order)}
    </article>
  `).join('');
}

function renderAdminOrdersView() {
  const container = document.getElementById('adminOrdersTable');
  if (!container) return;
  const smsNotice = document.getElementById('adminOrderSmsNotice');
  if (smsNotice) smsNotice.classList.toggle('hidden', appState.smsConfigured);
  if (appState.ordersError) {
    container.innerHTML = `<p class="text-danger p-3">${escapeHtml(appState.ordersError)}</p>`;
    return;
  }
  if (!appState.orders.length) {
    container.innerHTML = '<p class="text-muted p-3">No supply orders or pharmacist requests yet.</p>';
    return;
  }
  container.innerHTML = `
    <table class="data-table">
      <thead><tr><th>Order</th><th>Source → Destination</th><th>Status / ETA</th><th>Message & Tracking</th><th>Admin action</th></tr></thead>
      <tbody>
        ${appState.orders.map(order => `
          <tr>
            <td><strong>#${order.id} ${escapeHtml(order.medicine_name)} × ${order.quantity}</strong><br><span class="text-muted">${escapeHtml(order.order_type === 'pharmacist_request' ? 'Pharmacist request' : 'Admin order')}</span></td>
            <td>${order.source_outlet_name ? `${escapeHtml(order.source_outlet_name)} → ` : ''}${escapeHtml(order.outlet_name)}<br>${escapeHtml(order.outlet_location || '')}</td>
            <td><span class="badge badge-primary">${escapeHtml(order.status_label)}</span><br>${escapeHtml(formatOrderDate(order.estimated_delivery_at))}</td>
            <td>${order.message ? `<p>${escapeHtml(order.message)}</p>` : ''}${renderOrderTracking(order)}</td>
            <td>
              ${order.status === 'arrived' ? `<button class="btn btn-success btn-sm" onclick="confirmSupplyOrder(${order.id})">Confirm Delivery & Add Stock</button><br><span class="fs-sm">${escapeHtml(order.batch_number)} · expires ${escapeHtml(order.expiry_date)}</span>` : ''}
              ${!['delivered', 'cancelled', 'rejected'].includes(order.status) ? `<button class="btn btn-secondary btn-sm mt-2" onclick="cancelSupplyOrder(${order.id})">Cancel</button>` : ''}
            </td>
          </tr>
        `).join('')}
      </tbody>
    </table>
  `;
}

async function handlePharmacistOrderSubmit(event) {
  event.preventDefault();
  const message = document.getElementById('pharmacistOrderMessage').value.trim();
  const sourceOutletId = Number(document.getElementById('pharmacistOrderSource').value);
  if (!sourceOutletId) {
    showToast('Please choose a source warehouse.', 'error');
    return;
  }
  if (!appState.pharmacistOrderCart.length) {
    showToast('Add at least one medicine to the request.', 'error');
    return;
  }
  const res = await apiCall('/orders/request', 'POST', {
    items: appState.pharmacistOrderCart.map(item => ({
      medicine_id: item.medicine_id,
      quantity: item.quantity,
    })),
    source_outlet_id: sourceOutletId,
    message,
  });
  if (!res.success) {
    showToast(res.error || 'Unable to send order request.', 'error');
    return;
  }
  document.getElementById('pharmacistOrderForm').reset();
  appState.pharmacistOrderCart = [];
  renderOrderCart('pharmacistOrderCart', 'pharmacistOrderCart');
  showToast(`Order group #${res.data.group_id} sent to the Warehouse Manager.`, 'success');
  await fetchOrders();
}

async function handleAdminOrderSubmit(event) {
  event.preventDefault();
  const outletId = Number(document.getElementById('adminOrderOutlet').value);
  const sourceOutletId = Number(document.getElementById('adminOrderSource').value);
  const message = document.getElementById('adminOrderMessage').value.trim();
  if (!appState.adminOrderCart.length) {
    showToast('Add at least one medicine to the order.', 'error');
    return;
  }
  const res = await apiCall('/orders', 'POST', {
    outlet_id: outletId,
    source_outlet_id: sourceOutletId,
    items: appState.adminOrderCart.map(item => ({
      medicine_id: item.medicine_id,
      quantity: item.quantity,
    })),
    message,
  });
  if (!res.success) {
    showToast(res.error || 'Unable to send supply order.', 'error');
    return;
  }
  document.getElementById('adminSupplyOrderForm').reset();
  appState.adminOrderCart = [];
  renderOrderCart('adminOrderCart', 'adminOrderCart');
  showOrderActionToast(res, `Order group #${res.data.group_id} sent to the Warehouse Manager.`);
  await fetchOrders();
}

function addPharmacistOrderItem() {
  addOrderCartItem(
    'pharmacistOrderCart',
    'pharmacistOrderMedicine',
    'pharmacistOrderQuantity',
  );
}

function addAdminOrderItem() {
  addOrderCartItem(
    'adminOrderCart',
    'adminOrderMedicine',
    'adminOrderQuantity',
  );
}

function addOrderCartItem(cartKey, medicineSelectId, quantityInputId) {
  const medicineId = Number(document.getElementById(medicineSelectId).value);
  const quantity = Number(document.getElementById(quantityInputId).value);
  const medicine = appState.medicines.find(item => item.id === medicineId);
  if (!medicine || !Number.isInteger(quantity) || quantity <= 0) {
    showToast('Select a medicine and enter a valid quantity.', 'error');
    return;
  }

  const cart = appState[cartKey];
  const existing = cart.find(item => item.medicine_id === medicineId);
  if (existing) {
    existing.quantity += quantity;
  } else {
    cart.push({
      medicine_id: medicineId,
      medicine_name: medicine.name,
      quantity,
    });
  }
  document.getElementById(quantityInputId).value = '1';
  renderOrderCart(cartKey, cartKey);
}

function removeOrderCartItem(cartKey, medicineId) {
  appState[cartKey] = appState[cartKey].filter(item => item.medicine_id !== medicineId);
  renderOrderCart(cartKey, cartKey);
}

function renderOrderCart(cartKey, containerId) {
  const container = document.getElementById(containerId);
  if (!container) return;
  const cart = appState[cartKey];
  if (!cart.length) {
    container.innerHTML = '<p class="multi-item-cart-empty">No medicines added yet.</p>';
    return;
  }
  container.innerHTML = `
    <table class="data-table">
      <thead><tr><th>Medicine</th><th>Quantity</th><th></th></tr></thead>
      <tbody>
        ${cart.map(item => `
          <tr>
            <td><strong>${escapeHtml(item.medicine_name)}</strong></td>
            <td>${item.quantity}</td>
            <td><button type="button" class="btn btn-secondary btn-sm" onclick="removeOrderCartItem('${cartKey}', ${item.medicine_id})">Remove</button></td>
          </tr>
        `).join('')}
      </tbody>
    </table>
  `;
}

async function updateSupplyOrderStatus(orderId, status) {
  const messageInput = document.getElementById(`orderMessage-${orderId}`);
  const etaInput = document.getElementById(`orderEta-${orderId}`);
  const payload = {
    status,
    message: messageInput ? messageInput.value.trim() : ''
  };
  if (etaInput && etaInput.value) payload.estimated_delivery_at = new Date(etaInput.value).toISOString();
  if (status === 'arrived') {
    payload.batch_number = document.getElementById(`orderBatch-${orderId}`).value.trim();
    payload.expiry_date = document.getElementById(`orderExpiry-${orderId}`).value;
  }
  const res = await apiCall(`/orders/${orderId}/status`, 'PATCH', payload);
  if (!res.success) {
    showToast(res.error || 'Unable to update order status.', 'error');
    return;
  }
  showToast(`Order #${orderId} updated: ${res.data.order.status_label}.`, 'success');
  await fetchOrders();
}

async function confirmSupplyOrder(orderId) {
  const res = await apiCall(`/orders/${orderId}/confirm-delivery`, 'POST', {});
  if (!res.success) {
    showToast(res.error || 'Unable to confirm delivery.', 'error');
    return;
  }
  showOrderActionToast(res, `Delivery confirmed for order #${orderId}; outlet stock is now available.`);
  await refreshAllData();
}

async function cancelSupplyOrder(orderId) {
  if (!window.confirm(`Cancel supply order #${orderId}?`)) return;
  const res = await apiCall(`/orders/${orderId}/cancel`, 'POST', {});
  if (!res.success) {
    showToast(res.error || 'Unable to cancel order.', 'error');
    return;
  }
  showOrderActionToast(res, `Order #${orderId} cancelled.`);
  await fetchOrders();
}

function showOrderActionToast(res, successMessage) {
  if (res.data.sms_configured && !res.data.notification_sent) {
    showToast(`${successMessage} Admin SMS notification failed; check the SMS webhook.`, 'error');
  } else if (!res.data.sms_configured) {
    showToast(`${successMessage} SMS is not configured.`, 'info');
  } else {
    showToast(successMessage, 'success');
  }
}

function calculateTotalRevenueLive() {
  return appState.sales.reduce((sum, s) => sum + (s.total_price || 0), 0);
}

function calculateTotalProfitLive() {
  return appState.sales.reduce((sum, s) => {
    const med = appState.medicines.find(m => m.id === s.medicine_id);
    const cost = med ? (med.cost_price * s.quantity) : 0;
    return sum + (s.total_price - cost);
  }, 0);
}

async function renderFastMovingList() {
  const container = document.getElementById('fastMovingList');
  if (!container) return;

  const param = getActiveOutletParam();
  const res = await apiCall(`/report/fast-moving${param}`);
  let items = [];
  if (res.success && Array.isArray(res.data)) {
    items = res.data;
  }

  if (items.length === 0) {
    container.innerHTML = `<p class="text-muted p-3">No sales transactions recorded yet.</p>`;
    return;
  }

  container.innerHTML = items.map((item, idx) => `
    <div style="display:flex; justify-content:space-between; padding:10px 0; border-bottom:1px solid rgba(255,255,255,0.05);">
      <div>
        <strong>#${idx + 1} ${item.medicine_name}</strong>
      </div>
      <span class="badge badge-success">${item.total_sold || item.quantity_sold} units sold</span>
    </div>
  `).join('');
}

async function renderDashboardReplenishment() {
  const container = document.getElementById('dashboardReplenishmentAlerts');
  if (!container) return;
  const smsStatus = document.getElementById('smsNotificationStatus');
  if (smsStatus) {
    const shouldShow = currentUser && currentUser.role === 'admin' && !appState.smsConfigured;
    smsStatus.classList.toggle('hidden', !shouldShow);
  }

  if (appState.replenishmentError) {
    container.innerHTML = `<p class="text-danger p-3">${appState.replenishmentError}</p>`;
    return;
  }

  const suggestions = appState.replenishment;

  if (suggestions.length === 0) {
    container.innerHTML = `<p class="text-success p-3">✅ All stock levels across stores are clear!</p>`;
    return;
  }

  container.innerHTML = `
    <table class="data-table">
      <thead>
        <tr>
          <th>AI Admin Low Stock Notification</th>
          <th>Store & Location</th>
          <th>Medicine</th>
          <th>Stock Left</th>
          <th>Suggested Reorder</th>
        </tr>
      </thead>
      <tbody>
        ${suggestions.map(s => `
          <tr>
            <td><strong class="text-amber" style="font-size:0.85rem;">⚠️ ${s.message}</strong></td>
            <td><strong>${s.outlet_name || 'Store'}</strong><br><span class="text-muted fs-sm">📍 ${s.outlet_location || 'Main'}</span></td>
            <td><strong>${s.medicine}</strong></td>
            <td><span class="badge badge-danger">${s.current_stock} units left</span></td>
            <td><span class="badge badge-success">+${s.suggested_reorder} units</span></td>
          </tr>
        `).join('')}
      </tbody>
    </table>
  `;
}

function renderDashboardCharts(revenue, profit) {
  const ctx = document.getElementById('dashboardRevenueChart');
  if (!ctx) return;

  if (appState.revenueChart) appState.revenueChart.destroy();

  appState.revenueChart = new Chart(ctx, {
    type: 'bar',
    data: {
      labels: ['Current Live Period'],
      datasets: [
        {
          label: 'Live Revenue (₹)',
          data: [revenue],
          backgroundColor: 'rgba(6, 182, 212, 0.75)',
          borderRadius: 6
        },
        {
          label: 'Net Estimated Profit (₹)',
          data: [profit],
          backgroundColor: 'rgba(16, 185, 129, 0.75)',
          borderRadius: 6
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { labels: { color: '#94a3b8' } }
      },
      scales: {
        x: { ticks: { color: '#94a3b8' }, grid: { display: false } },
        y: { ticks: { color: '#94a3b8' }, grid: { color: 'rgba(255,255,255,0.05)' } }
      }
    }
  });
}

// ==================== POS BILLING VIEW ====================
function renderPOSView() {
  updatePOSPriceInfo();
  renderPOSCart();
  renderRecentSalesTable();
}

function updatePOSPriceInfo() {
  const medId = parseInt(document.getElementById('posMedicine').value);
  const med = appState.medicines.find(m => m.id === medId);
  const selectedOutletVal = document.getElementById('currentOutletSelect') ? document.getElementById('currentOutletSelect').value : '';

  const warningEl = document.getElementById('posAllOutletsWarning');
  const breakdownEl = document.getElementById('posStoreBreakdown');
  const submitBtn = document.getElementById('posSubmitBtn');

  const isAllOutlets = (selectedOutletVal === 'all' || !selectedOutletVal);

  if (isAllOutlets) {
    if (warningEl) warningEl.classList.remove('hidden');
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.innerText = '⚠️ Billing Disabled for "All Outlets"';
    }
  } else {
    if (warningEl) warningEl.classList.add('hidden');
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.innerText = '✅ Complete Checkout';
    }
  }

  if (!med) {
    document.getElementById('posUnitPrice').innerText = '₹0.00';
    document.getElementById('posCostPrice').innerText = '₹0.00';
    document.getElementById('posAvailableStock').innerText = '0 units';
    if (breakdownEl) {
      breakdownEl.style.display = 'none';
      breakdownEl.innerHTML = '';
    }
    updatePOSTotal();
    return;
  }

  document.getElementById('posUnitPrice').innerText = `₹${med.price.toFixed(2)}`;
  document.getElementById('posCostPrice').innerText = `₹${med.cost_price ? med.cost_price.toFixed(2) : '0.00'}`;

  if (isAllOutlets) {
    // Sum stock across ALL outlets
    const allBatches = appState.batches.filter(b => b.medicine_id === medId);
    const totalStock = allBatches.reduce((sum, b) => sum + b.quantity, 0);

    const stockEl = document.getElementById('posAvailableStock');
    stockEl.innerText = `${totalStock} units (All Stores Combined)`;
    stockEl.className = totalStock > 10 ? 'text-success' : 'text-danger';

    // Build store-by-store breakdown
    if (breakdownEl) {
      breakdownEl.style.display = 'block';
      let breakdownHtml = `<p style="margin-bottom:6px; font-weight:600; color:#06b6d4;">🏬 Stock Quantity Breakdown by Store:</p><ul style="padding-left:18px; margin:0;">`;
      
      if (appState.outlets.length === 0) {
        breakdownHtml += `<li>No outlets configured</li>`;
      } else {
        appState.outlets.forEach(o => {
          const storeBatches = allBatches.filter(b => b.outlet_id === o.id);
          const storeQty = storeBatches.reduce((sum, b) => sum + b.quantity, 0);
          const badgeClass = storeQty > 5 ? 'badge-success' : (storeQty > 0 ? 'badge-warning' : 'badge-danger');
          breakdownHtml += `<li style="margin-bottom:4px;"><strong>${o.name}</strong> (${o.location || 'Main'}): <span class="badge ${badgeClass}">${storeQty} units</span></li>`;
        });
      }
      breakdownHtml += `</ul>`;
      breakdownEl.innerHTML = breakdownHtml;
    }
  } else {
    // Specific outlet selected
    const outletId = parseInt(selectedOutletVal);
    const outletBatches = appState.batches.filter(b => b.medicine_id === medId && b.outlet_id === outletId);
    const stock = outletBatches.reduce((sum, b) => sum + b.quantity, 0);

    const stockEl = document.getElementById('posAvailableStock');
    stockEl.innerText = `${stock} units`;
    stockEl.className = stock > 10 ? 'text-success' : 'text-danger';

    if (breakdownEl) {
      breakdownEl.style.display = 'none';
      breakdownEl.innerHTML = '';
    }
  }

  updatePOSTotal();
}

function updatePOSTotal() {
  const medId = parseInt(document.getElementById('posMedicine').value);
  const qty = parseInt(document.getElementById('posQuantity').value) || 1;
  const med = appState.medicines.find(m => m.id === medId);

  const price = med ? med.price : 0;
  const total = price * qty;

  const cartTotal = appState.posCart.reduce((sum, item) => sum + item.price * item.quantity, 0);
  const displayedTotal = appState.posCart.length ? cartTotal : total;
  document.getElementById('posSubtotal').innerText = `₹${displayedTotal.toFixed(2)}`;
  document.getElementById('posGrandTotal').innerText = `₹${displayedTotal.toFixed(2)}`;
}

function addPOSCartItem() {
  const medId = parseInt(document.getElementById('posMedicine').value);
  const quantity = parseInt(document.getElementById('posQuantity').value);
  const med = appState.medicines.find(item => item.id === medId);
  const selectedOutletVal = document.getElementById('currentOutletSelect').value;
  if (!med || !quantity || quantity <= 0) {
    showToast('Select a medicine and enter a valid quantity.', 'error');
    return;
  }
  if (!selectedOutletVal || selectedOutletVal === 'all') {
    showToast('Select a specific outlet before adding medicines.', 'error');
    return;
  }

  const outletId = parseInt(selectedOutletVal);
  const available = appState.batches
    .filter(batch => batch.medicine_id === medId && batch.outlet_id === outletId)
    .reduce((sum, batch) => sum + batch.quantity, 0);
  const existing = appState.posCart.find(item => item.medicine_id === medId);
  const requested = quantity + (existing ? existing.quantity : 0);
  if (requested > available) {
    showToast(`Only ${available} units of ${med.name} are available at this outlet.`, 'error');
    return;
  }

  if (existing) {
    existing.quantity = requested;
  } else {
    appState.posCart.push({
      medicine_id: med.id,
      medicine_name: med.name,
      quantity,
      price: med.price,
    });
  }
  document.getElementById('posQuantity').value = '1';
  renderPOSCart();
}

function removePOSCartItem(medicineId) {
  appState.posCart = appState.posCart.filter(item => item.medicine_id !== medicineId);
  renderPOSCart();
}

function renderPOSCart() {
  const container = document.getElementById('posCartItems');
  if (!container) return;
  if (!appState.posCart.length) {
    container.innerHTML = '<p class="multi-item-cart-empty">No medicines added yet.</p>';
    updatePOSTotal();
    return;
  }
  container.innerHTML = `
    <table class="data-table">
      <thead><tr><th>Medicine</th><th>Qty</th><th>Amount</th><th></th></tr></thead>
      <tbody>
        ${appState.posCart.map(item => `
          <tr>
            <td><strong>${escapeHtml(item.medicine_name)}</strong></td>
            <td>${item.quantity}</td>
            <td>₹${(item.price * item.quantity).toFixed(2)}</td>
            <td><button type="button" class="btn btn-secondary btn-sm" onclick="removePOSCartItem(${item.medicine_id})">Remove</button></td>
          </tr>
        `).join('')}
      </tbody>
    </table>
  `;
  updatePOSTotal();
}

async function handlePOSSubmit(event) {
  event.preventDefault();
  const selectedOutletVal = document.getElementById('currentOutletSelect') ? document.getElementById('currentOutletSelect').value : '';

  if (selectedOutletVal === 'all' || !selectedOutletVal) {
    showToast('Cannot perform billing operation when "All Outlets" is selected. Please select a specific store.', 'error');
    return;
  }

  const customerId = parseInt(document.getElementById('posCustomer').value) || null;
  const outletId = parseInt(selectedOutletVal);

  if (!outletId) {
    showToast('Please create or select an outlet first!', 'error');
    return;
  }

  if (!appState.posCart.length) {
    showToast('Add at least one medicine to the cart.', 'error');
    return;
  }

  const res = await apiCall('/sales/sell', 'POST', {
    outlet_id: outletId,
    customer_id: customerId,
    items: appState.posCart.map(item => ({
      medicine_id: item.medicine_id,
      quantity: item.quantity,
    })),
  });

  if (res.success && res.data.invoice) {
    showToast('Sale completed successfully!', 'success');
    renderInvoiceModal(res.data.invoice);
    appState.posCart = [];
    renderPOSCart();
    await refreshAllData();
  } else {
    showToast(res.error || 'Sale transaction failed', 'error');
  }
}

function renderInvoiceModal(inv) {
  const modalBody = document.getElementById('invoiceModalBody');
  const items = Array.isArray(inv.items) && inv.items.length
    ? inv.items
    : [{
        medicine_name: inv.medicine_name,
        quantity: inv.quantity,
        price_per_unit: inv.price_per_unit,
        total_price: inv.total_price,
      }];
  modalBody.innerHTML = `
    <div style="text-align:center; padding:10px; border-bottom:1px dashed rgba(255,255,255,0.15);">
      <h2>✚ ${escapeHtml(inv.shop_name || 'AI-BOS Pharmacy')}</h2>
      <p>Tax Invoice #: <strong>${inv.invoice_id || inv.invoice_number}</strong></p>
      <p class="text-muted fs-sm">Date: ${inv.timestamp}</p>
      <p class="text-muted fs-sm">Outlet: <strong>${escapeHtml(inv.outlet_name || 'Outlet')}</strong>${inv.outlet_location ? ` — ${escapeHtml(inv.outlet_location)}` : ''}</p>
    </div>
    <div style="padding:16px 0;">
      ${items.map(item => `
        <div style="display:flex; justify-content:space-between; margin-bottom:8px;">
          <span><strong>${escapeHtml(item.medicine_name)}</strong> × ${item.quantity}</span>
          <span>₹${Number(item.total_price).toFixed(2)}</span>
        </div>
        <div style="display:flex; justify-content:space-between; margin-bottom:8px; color:var(--text-muted); font-size:12px;">
          <span>Unit Price:</span>
          <span>₹${Number(item.price_per_unit).toFixed(2)}</span>
        </div>
      `).join('')}
      <hr style="border-color:rgba(255,255,255,0.1); margin:12px 0;">
      <div style="display:flex; justify-content:space-between; font-size:18px;">
        <strong>Total Paid:</strong>
        <strong class="text-primary-glow">₹${inv.total_price.toFixed(2)}</strong>
      </div>
    </div>
  `;
  openModal('invoiceModal');
}

function printInvoice() {
  window.print();
}

function closeInvoiceModal(event) {
  if (event.target === event.currentTarget) closeModal('invoiceModal');
}

function renderRecentSalesTable() {
  const container = document.getElementById('recentSalesTable');
  if (!container) return;

  if (appState.sales.length === 0) {
    container.innerHTML = `<p class="text-muted p-4 text-center">No sales completed yet.</p>`;
    return;
  }

  const grouped = [];
  const byTransaction = new Map();
  appState.sales.forEach(sale => {
    const key = sale.transaction_id || `sale-${sale.id}`;
    if (!byTransaction.has(key)) {
      const group = {
        invoice_number: sale.invoice_number,
        transaction_id: sale.transaction_id,
        items: [],
        total_price: 0,
        quantity: 0,
        customer_name: sale.customer_name,
        timestamp: sale.timestamp,
      };
      byTransaction.set(key, group);
      grouped.push(group);
    }
    const group = byTransaction.get(key);
    group.items.push(sale);
    group.total_price += sale.total_price;
    group.quantity += sale.quantity;
  });

  container.innerHTML = `
    <table class="data-table">
      <thead>
        <tr>
          <th>Invoice #</th>
          <th>Medicine</th>
          <th>Qty</th>
          <th>Total (₹)</th>
          <th>Customer</th>
          <th>Timestamp</th>
        </tr>
      </thead>
      <tbody>
        ${grouped.map(s => `
          <tr>
            <td><code>${s.invoice_number || 'INV-' + s.id}</code></td>
            <td>${s.items.map(item => `<strong>${escapeHtml(item.medicine_name)}</strong> × ${item.quantity}`).join('<br>')}</td>
            <td>${s.quantity}</td>
            <td>₹${s.total_price.toFixed(2)}</td>
            <td>${s.customer_name || 'Walk-in'}</td>
            <td class="text-muted fs-sm">${s.timestamp}</td>
          </tr>
        `).join('')}
      </tbody>
    </table>
  `;
}

// ==================== INVENTORY VIEW ====================
function renderInventoryView() {
  renderMedicinesTable();
  renderBatchesTable();
}

function renderMedicinesTable() {
  const container = document.getElementById('medicinesTableWrapper');
  if (!container) return;

  if (appState.medicines.length === 0) {
    container.innerHTML = `<p class="text-muted p-4 text-center">No medicines in catalog. Click <strong>"Add New Medicine"</strong> to begin.</p>`;
    return;
  }

  container.innerHTML = `
    <table class="data-table" id="medicinesTable">
      <thead>
        <tr>
          <th>ID</th>
          <th>Medicine Name</th>
          <th>Category</th>
          <th>Selling Price (₹)</th>
          <th>Cost Price (₹)</th>
          <th>Margin</th>
          <th>Low-stock alert</th>
          <th>Store Stock Breakdown</th>
        </tr>
      </thead>
      <tbody>
        ${appState.medicines.map(m => {
          const cost = m.cost_price || 0;
          const margin = m.price > 0 ? (((m.price - cost) / m.price) * 100).toFixed(0) : 0;
          
          const medBatches = appState.batches.filter(b => b.medicine_id === m.id);
          const totalQty = medBatches.reduce((sum, b) => sum + b.quantity, 0);
          
          let breakdownList = '';
          if (appState.outlets.length > 0) {
            breakdownList = appState.outlets.map(o => {
              const oQty = medBatches.filter(b => b.outlet_id === o.id).reduce((sum, b) => sum + b.quantity, 0);
              return `<span style="display:inline-block; margin-right:6px; margin-bottom:4px; font-size:0.75rem;" class="badge ${oQty > 5 ? 'badge-info' : (oQty > 0 ? 'badge-warning' : 'badge-danger')}">${o.name}: ${oQty} units</span>`;
            }).join('');
          } else {
            breakdownList = `<span class="text-muted fs-sm">No outlets</span>`;
          }

          return `
            <tr>
              <td>#${m.id}</td>
              <td><strong>${m.name}</strong><br><span class="text-muted fs-sm">${m.description || ''}</span></td>
              <td><span class="badge badge-primary">${m.category}</span></td>
              <td>₹${m.price.toFixed(2)}</td>
              <td>₹${cost.toFixed(2)}</td>
              <td><span class="badge badge-success">+${margin}%</span></td>
              <td>
                <div style="display:flex; gap:6px; align-items:center; min-width:150px;">
                  <input id="reorderLevel-${m.id}" type="number" min="0" step="1" class="form-control" value="${m.reorder_level ?? 0}" aria-label="Low stock alert level for ${m.name}">
                  <button class="btn btn-secondary btn-sm" type="button" onclick="saveMedicineReorderLevel(${m.id})">Save</button>
                </div>
              </td>
              <td>
                <strong class="text-cyan">${totalQty} units total</strong><br>
                ${breakdownList}
              </td>
            </tr>
          `;
        }).join('')}
      </tbody>
    </table>
  `;
}

function renderBatchesTable() {
  const container = document.getElementById('batchesTableWrapper');
  if (!container) return;

  if (appState.batches.length === 0) {
    container.innerHTML = `<p class="text-muted p-4 text-center">No stock batches received yet. Click <strong>"Receive Stock Batch"</strong> to add stock.</p>`;
    return;
  }

  container.innerHTML = `
    <table class="data-table" id="batchesTable">
      <thead>
        <tr>
          <th>Batch #</th>
          <th>Medicine Name</th>
          <th>Quantity</th>
          <th>Expiry Date</th>
          <th>Outlet</th>
          <th>Status</th>
        </tr>
      </thead>
      <tbody>
        ${appState.batches.map(b => {
          const isExpiring = new Date(b.expiry_date) < new Date(Date.now() + 30*24*60*60*1000);
          return `
            <tr>
              <td><code>${b.batch_number}</code></td>
              <td><strong>${b.medicine_name}</strong></td>
              <td>${b.quantity} units</td>
              <td>${b.expiry_date}</td>
              <td>${b.outlet_name || 'Outlet'}</td>
              <td>
                ${isExpiring 
                  ? '<span class="badge badge-danger">Expiring Soon</span>' 
                  : '<span class="badge badge-success">Good Stock</span>'}
              </td>
            </tr>
          `;
        }).join('')}
      </tbody>
    </table>
  `;
}

function filterMedicinesTable() {
  const q = document.getElementById('medicineSearchInput').value.toLowerCase();
  const rows = document.querySelectorAll('#medicinesTable tbody tr');
  rows.forEach(row => {
    const text = row.innerText.toLowerCase();
    row.style.display = text.includes(q) ? '' : 'none';
  });
}

function filterBatchesTable() {
  const q = document.getElementById('batchSearchInput').value.toLowerCase();
  const rows = document.querySelectorAll('#batchesTable tbody tr');
  rows.forEach(row => {
    const text = row.innerText.toLowerCase();
    row.style.display = text.includes(q) ? '' : 'none';
  });
}

async function handleAddMedicineSubmit(event) {
  event.preventDefault();
  const name = document.getElementById('medName').value.trim();
  const description = document.getElementById('medDescription').value.trim();
  const price = parseFloat(document.getElementById('medPrice').value);
  const cost_price = parseFloat(document.getElementById('medCostPrice').value);
  const category = document.getElementById('medCategory').value;
  const reorder_level = parseInt(document.getElementById('medReorderLevel').value, 10);

  const res = await apiCall('/medicine/add', 'POST', { name, description, price, cost_price, category, reorder_level });
  if (res.success) {
    showToast('Medicine added to catalog!', 'success');
    closeModal('addMedicineModal');
    await refreshAllData();
  } else {
    showToast(res.error || 'Failed to add medicine', 'error');
  }
}

async function saveMedicineReorderLevel(medicineId) {
  const input = document.getElementById(`reorderLevel-${medicineId}`);
  const reorder_level = input ? Number(input.value) : NaN;
  if (!Number.isInteger(reorder_level) || reorder_level < 0) {
    showToast('Enter a whole-number stock alert level of 0 or more.', 'error');
    return;
  }
  const result = await apiCall(`/medicine/${medicineId}/reorder-level`, 'PUT', { reorder_level });
  if (!result.success) {
    showToast(result.error || 'Could not update the stock alert level.', 'error');
    return;
  }
  showToast('Low-stock alert level saved.', 'success');
  await refreshAllData();
}

async function handleAddBatchSubmit(event) {
  event.preventDefault();
  const medicine_id = parseInt(document.getElementById('batchMedicine').value);
  const batch_number = document.getElementById('batchNumber').value.trim();
  const expiry_date = document.getElementById('batchExpiry').value;
  const quantity = parseInt(document.getElementById('batchQuantity').value);
  const outlet_id = parseInt(document.getElementById('batchOutlet').value);

  if (!medicine_id || !outlet_id) {
    showToast('Please create medicine and outlet first', 'error');
    return;
  }

  const res = await apiCall('/batch/add', 'POST', { medicine_id, batch_number, expiry_date, quantity, outlet_id });
  if (res.success) {
    showToast('Stock batch received successfully!', 'success');
    closeModal('addBatchModal');
    await refreshAllData();
  } else {
    showToast(res.error || 'Failed to add batch', 'error');
  }
}

// ==================== OUTLETS & CUSTOMERS VIEW ====================
function renderOutletsView() {
  renderOutletsList();
  renderCustomersTable();
}

function renderOutletsList() {
  const container = document.getElementById('outletsList');
  if (!container) return;

  if (appState.outlets.length === 0) {
    container.innerHTML = `<p class="text-muted p-3">No outlets created yet. Click <strong>"Add New Outlet"</strong> to create one.</p>`;
    return;
  }

  container.innerHTML = appState.outlets.map(o => `
    <div class="glass-card p-3 mb-3 border-cyan" style="background:rgba(255,255,255,0.03); border-radius:12px; padding:16px;">
      <div style="display:flex; justify-content:space-between; align-items:center;">
        <h4>🏪 ${o.name}</h4>
        <span class="badge badge-primary">${o.type}</span>
      </div>
      <p class="text-muted fs-sm mt-1">📍 Location: ${o.location}</p>
    </div>
  `).join('');
}

function renderCustomersTable() {
  const container = document.getElementById('customersTableWrapper');
  if (!container) return;

  if (appState.customers.length === 0) {
    container.innerHTML = `<p class="text-muted p-4 text-center">No customers registered yet.</p>`;
    return;
  }

  container.innerHTML = `
    <table class="data-table">
      <thead>
        <tr>
          <th>ID</th>
          <th>Customer Name</th>
          <th>Type</th>
          <th>Contact</th>
        </tr>
      </thead>
      <tbody>
        ${appState.customers.map(c => `
          <tr>
            <td>#${c.id}</td>
            <td><strong>${c.name}</strong></td>
            <td><span class="badge badge-info">${c.type}</span></td>
            <td>${c.contact || 'N/A'}</td>
          </tr>
        `).join('')}
      </tbody>
    </table>
  `;
}

async function handleAddOutletSubmit(event) {
  event.preventDefault();
  const name = document.getElementById('outletName').value.trim();
  const location = document.getElementById('outletLocation').value.trim();
  const type = document.getElementById('outletType').value;

  const res = await apiCall('/outlet/add', 'POST', { name, location, type });
  if (res.success) {
    showToast('Outlet created!', 'success');
    closeModal('addOutletModal');
    await refreshAllData();
  } else {
    showToast(res.error || 'Failed to create outlet', 'error');
  }
}

async function handleAddCustomerSubmit(event) {
  event.preventDefault();
  const name = document.getElementById('custName').value.trim();
  const type = document.getElementById('custType').value;
  const contact = document.getElementById('custContact').value.trim();

  const res = await apiCall('/customer/add', 'POST', { name, type, contact });
  if (res.success) {
    showToast('Customer recorded!', 'success');
    closeModal('addCustomerModal');
    await refreshAllData();
  } else {
    showToast(res.error || 'Failed to add customer', 'error');
  }
}

// ==================== REPORTS VIEW ====================
async function renderReportsView() {
  if (!authToken) return;
  const param = getActiveOutletParam();

  const perfRes = await apiCall(`/report/outlet-performance${param}`);
  let perfData = (perfRes.success && Array.isArray(perfRes.data)) ? perfRes.data : [];

  const topRes = await apiCall(`/report/top-medicines${param}`);
  let topData = (topRes.success && Array.isArray(topRes.data)) ? topRes.data : [];

  // Render Outlet Chart
  const ctxOutlet = document.getElementById('outletPerformanceChart');
  if (ctxOutlet) {
    if (appState.outletChart) appState.outletChart.destroy();
    appState.outletChart = new Chart(ctxOutlet, {
      type: 'bar',
      data: {
        labels: perfData.length > 0 ? perfData.map(p => p.outlet_name) : ['No Outlets'],
        datasets: [{
          label: 'Revenue (₹)',
          data: perfData.length > 0 ? perfData.map(p => p.total_revenue) : [0],
          backgroundColor: '#06b6d4'
        }]
      },
      options: { responsive: true, maintainAspectRatio: false }
    });
  }

  // Render Top Meds Chart
  const ctxTop = document.getElementById('topMedicinesChart');
  if (ctxTop) {
    if (appState.topMedsChart) appState.topMedsChart.destroy();
    appState.topMedsChart = new Chart(ctxTop, {
      type: 'doughnut',
      data: {
        labels: topData.length > 0 ? topData.map(t => t.medicine_name) : ['No Sales'],
        datasets: [{
          data: topData.length > 0 ? topData.map(t => t.quantity_sold || t.total_sold) : [1],
          backgroundColor: ['#06b6d4', '#10b981', '#6366f1', '#f59e0b', '#ef4444']
        }]
      },
      options: { responsive: true, maintainAspectRatio: false }
    });
  }

  // Render Store P&L Table
  const pnlContainer = document.getElementById('storePnLTableWrapper');
  if (pnlContainer) {
    if (perfData.length === 0) {
      pnlContainer.innerHTML = `<p class="text-muted p-4 text-center">No store sales data available yet.</p>`;
    } else {
      pnlContainer.innerHTML = `
        <table class="data-table">
          <thead>
            <tr>
              <th>Store Name</th>
              <th>Location</th>
              <th>Total Revenue (Income)</th>
              <th>Cost of Goods (COGS)</th>
              <th>Net Profit / Loss</th>
              <th>Profit Margin</th>
              <th>Total Sales</th>
              <th>Top Selling Medicine</th>
              <th>Performance Status</th>
            </tr>
          </thead>
          <tbody>
            ${perfData.map((p, idx) => {
              const isTop = idx === 0 && p.total_revenue > 0;
              const isProfit = p.total_profit >= 0;
              return `
                <tr ${isTop ? 'style="background: rgba(6, 182, 212, 0.08);"' : ''}>
                  <td>
                    <strong>${p.outlet_name}</strong>
                    ${isTop ? ' <span class="badge badge-success">🔥 Fastest Selling Store</span>' : ''}
                  </td>
                  <td>📍 ${p.location || 'Main'}</td>
                  <td>₹${(p.total_revenue || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</td>
                  <td>₹${(p.total_cost || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</td>
                  <td class="${isProfit ? 'text-success' : 'text-danger'}" style="font-weight:600;">
                    ${isProfit ? '+' : ''}₹${(p.total_profit || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                  </td>
                  <td><span class="badge ${isProfit ? 'badge-success' : 'badge-danger'}">${p.profit_margin || 0}%</span></td>
                  <td>${p.total_sales || 0} orders</td>
                  <td><strong>${p.top_medicine || 'N/A'}</strong> ${p.top_medicine_qty ? `(${p.top_medicine_qty} sold)` : ''}</td>
                  <td>
                    ${isTop 
                      ? '<span class="badge badge-cyan">Top Performer</span>' 
                      : (isProfit ? '<span class="badge badge-success">Profitable</span>' : '<span class="badge badge-warning">Low Margin</span>')}
                  </td>
                </tr>
              `;
            }).join('')}
          </tbody>
        </table>
      `;
    }
  }
}

// ==================== MEDS AI HUB ====================
function renderAIHubView() {
  runAIDemandPrediction({ automatic: true });
  if (currentUser && currentUser.role === 'pharmacist') {
    return;
  }
  loadAIReplenishment();
}

const CHAT_SUGGESTIONS = [
  'What is my total revenue?',
  'How many sales happened?',
  'Which medicines sold the most?',
  'What stock is running low?',
  'Which batches expire soon?',
  'Which outlet performed best?',
  'What is my profit margin?',
  'What should I restock?',
  'Show me the latest sales summary',
  'Which medicines have the highest demand?'
];

function renderChatSuggestions() {
  const container = document.getElementById('chatSuggestions');
  if (!container) return;

  const shuffled = [...CHAT_SUGGESTIONS];
  for (let i = shuffled.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [shuffled[i], shuffled[j]] = [shuffled[j], shuffled[i]];
  }

  container.replaceChildren();
  shuffled.slice(0, 3).forEach(question => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'chat-suggestion';
    button.textContent = question;
    button.addEventListener('click', () => submitAIChatQuery(question));
    container.appendChild(button);
  });
}

async function handleAIChatSubmit(event) {
  event.preventDefault();
  const input = document.getElementById('aiQueryInput');
  const query = input.value.trim();
  if (!query) return;

  await submitAIChatQuery(query);
}

async function submitAIChatQuery(query) {
  const input = document.getElementById('aiQueryInput');
  appendChatMessage(query, 'user');
  if (input) input.value = '';

  const res = await apiCall('/ai/chat', 'POST', { query });
  if (res.success && res.data.response) {
    appendChatMessage(res.data.response, 'bot');
  } else {
    appendChatMessage("I am connected to your Meds live database. Ask me about your revenue, sales count, top medicines, stock levels, or expiring batches!", 'bot');
  }
}

function appendChatMessage(text, sender) {
  const container = document.getElementById('chatMessages');
  const bubble = document.createElement('div');
  bubble.className = `chat-bubble ${sender}`;
  bubble.innerText = text;
  container.appendChild(bubble);
  container.scrollTop = container.scrollHeight;
}

async function runAIDemandPrediction(options = {}) {
  const medId = document.getElementById('aiPredictMedSelect').value;
  const resultBox = document.getElementById('aiPredictionResult');
  if (!medId) {
    resultBox.innerHTML = `⚠️ Please add a medicine first.`;
    return;
  }
  const now = Date.now();
  if (options.automatic && now - appState.lastDemandPredictionAt < 60 * 60 * 1000) {
    return;
  }
  appState.lastDemandPredictionAt = now;
  resultBox.innerText = 'Calculating the next 7 days from recent sales...';

  const res = await apiCall(`/ai/predict/${medId}${getActiveOutletParam()}`);
  if (res.success && Number.isInteger(res.data.predicted_demand)) {
    const label = res.data.status === 'limited_estimate'
      ? 'Limited demand estimate'
      : 'Estimated demand';
    resultBox.innerHTML = `🔮 <strong>${label} for the next ${res.data.forecast_days} days:</strong> <span class="badge badge-success">${res.data.predicted_demand} units</span><br><small>${res.data.message} Based on ${res.data.observations} sales over ${res.data.observed_days} days.</small>`;
  } else if (res.success) {
    resultBox.innerHTML = `🔮 <strong>Prediction unavailable:</strong> ${res.data.message || 'Not enough recent sales history.'}`;
  } else {
    resultBox.innerHTML = `🔮 <strong>Prediction failed:</strong> ${res.error || 'Unable to load the forecast.'}`;
  }
}

function startAutomaticDemandPrediction() {
  if (appState.demandPredictionTimer) return;
  appState.demandPredictionTimer = window.setInterval(() => {
    const allowedRoles = ['admin', 'pharmacist'];
    if (
      document.visibilityState === 'visible'
      && authToken
      && currentUser
      && allowedRoles.includes(currentUser.role)
    ) {
      runAIDemandPrediction({ automatic: true });
    }
  }, 60 * 60 * 1000);
}

async function runAIAnomalyDetection() {
  const resultBox = document.getElementById('aiAnomalyResult');
  resultBox.innerText = 'Scanning transaction log with Isolation Forest...';

  const res = await apiCall('/ai/anomalies');
  if (res.success && res.data.anomalies_found !== undefined) {
    resultBox.innerHTML = `🚨 <strong>Scan Complete:</strong> Found <span class="badge badge-warning">${res.data.anomalies_found} anomalies</span> out of ${res.data.total_records} transactions.`;
  } else {
    resultBox.innerHTML = `🚨 <strong>Scan Complete:</strong> ${res.data.message || '0 transaction anomalies detected.'}`;
  }
}

async function loadAIReplenishment() {
  const container = document.getElementById('aiReplenishmentTable');
  if (!container) return;

  await fetchReplenishment();
  const suggestions = appState.replenishment;

  if (suggestions.length === 0) {
    container.innerHTML = `<p class="text-success p-4 text-center">✅ All medicine stock levels across stores are clear!</p>`;
    return;
  }

  container.innerHTML = `
    <table class="data-table">
      <thead>
        <tr>
          <th>AI Admin Suggestion Alert</th>
          <th>Store & Location</th>
          <th>Medicine</th>
          <th>Current Stock</th>
          <th>Suggested Reorder</th>
        </tr>
      </thead>
      <tbody>
        ${suggestions.map(s => `
          <tr>
            <td><strong class="text-amber" style="font-size:0.85rem;">⚠️ ${s.message}</strong></td>
            <td><strong>${s.outlet_name || 'Store'}</strong><br><span class="text-muted fs-sm">📍 ${s.outlet_location || 'Main'}</span></td>
            <td><strong>${s.medicine}</strong></td>
            <td><span class="badge badge-danger">${s.current_stock} units left</span></td>
            <td><span class="badge badge-success">+${s.suggested_reorder} units</span></td>
          </tr>
        `).join('')}
      </tbody>
    </table>
  `;
}

// ==================== MODAL UTILITIES ====================
function openModal(modalId) {
  const modal = document.getElementById(modalId);
  if (modal) modal.classList.add('active');
}

function closeModal(modalId) {
  const modal = document.getElementById(modalId);
  if (modal) modal.classList.remove('active');
}

// Global Window Mappings
window.toggleAuthMode = toggleAuthMode;
window.handleAuthSubmit = handleAuthSubmit;
window.logoutUser = logoutUser;
window.switchTab = switchTab;
window.showSubTab = showSubTab;
window.openModal = openModal;
window.closeModal = closeModal;
window.closeInvoiceModal = closeInvoiceModal;
window.printInvoice = printInvoice;
window.handleAddMedicineSubmit = handleAddMedicineSubmit;
window.handleAddBatchSubmit = handleAddBatchSubmit;
window.handleAddOutletSubmit = handleAddOutletSubmit;
window.handleAddCustomerSubmit = handleAddCustomerSubmit;
window.handlePharmacistOrderSubmit = handlePharmacistOrderSubmit;
window.handleAdminOrderSubmit = handleAdminOrderSubmit;
window.updateSupplyOrderStatus = updateSupplyOrderStatus;
window.confirmSupplyOrder = confirmSupplyOrder;
window.cancelSupplyOrder = cancelSupplyOrder;
window.handlePOSSubmit = handlePOSSubmit;
window.handleAIChatSubmit = handleAIChatSubmit;
window.runAIDemandPrediction = runAIDemandPrediction;
window.runAIAnomalyDetection = runAIAnomalyDetection;
window.loadAIReplenishment = loadAIReplenishment;
window.filterMedicinesTable = filterMedicinesTable;
window.filterBatchesTable = filterBatchesTable;
window.updatePOSPriceInfo = updatePOSPriceInfo;
window.updatePOSTotal = updatePOSTotal;
window.addPOSCartItem = addPOSCartItem;
window.removePOSCartItem = removePOSCartItem;
window.addPharmacistOrderItem = addPharmacistOrderItem;
window.addAdminOrderItem = addAdminOrderItem;
window.removeOrderCartItem = removeOrderCartItem;
window.refreshAllData = refreshAllData;

