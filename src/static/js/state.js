export const HIDDEN_CATEGORY_CODES = ["TOOLS"];

export function createEmptyFilters() {
  return {
    query: "",
    categoryId: "",
    minPrice: "",
    maxPrice: "",
    inStockOnly: false,
    parameterId: "",
    specOperator: "contains",
    specValue: "",
    sortBy: "default",
  };
}

export const state = {
  categories: [],
  measurementUnits: [],
  parameters: [],
  products: [],
  productCache: {},
  productPage: {
    total: 0,
    limit: 24,
    offset: 0,
  },
  databaseInfo: {
    categories_count: 0,
    products_count: 0,
    parameter_values_count: 0,
  },
  enumerations: [],
  enumerationDetails: [],
  enumValues: {},
  cart: loadCart(),
  auth: loadAuth(),
  draftFilters: createEmptyFilters(),
  appliedFilters: createEmptyFilters(),
  editingCategoryId: null,
  editingProductId: null,
  orders: { offset: 0, limit: 10, total: 0, requestId: 0, specificationId: 0, creating: false },
  configuration: { context: "", requestId: 0, templates: [], variants: [], busy: false },
  bom: { configurationSelection: null, product: null, versions: [], versionId: null, tree: [], calculation: null,
    editingItemId: null, editorMode: "add", requestId: 0, sessionId: 0, busy: false, loading: false,
    componentRequestId: 0, componentLoading: false, productionQuantity: "1" },
  technology: {
    sessionId: 0, requestId: 0, product: null, operations: [], typicalProcess: null,
    typicalProcesses: [], dictionaries: null, selectedOperationId: null, editingOperationId: null,
    busy: false, loading: false, results: null, productionQuantity: "1",
    dictionariesLoaded: false,
    selectedTypicalId: null, tpOperations: [], selectedTpOperationId: null,
    serviceProducts: [],
  },
};

export const els = {
  ordersRefresh: document.querySelector("#ordersRefresh"),
  ordersStatus: document.querySelector("#ordersStatus"),
  ordersList: document.querySelector("#ordersList"),
  ordersPage: document.querySelector("#ordersPage"),
  ordersPrevious: document.querySelector("#ordersPrevious"),
  ordersNext: document.querySelector("#ordersNext"),
  orderCreatePanel: document.querySelector("#orderCreatePanel"),
  orderCreateButton: document.querySelector("#orderCreateButton"),
  orderCreateHint: document.querySelector("#orderCreateHint"),
  orderCreateStatus: document.querySelector("#orderCreateStatus"),
  orderDialog: document.querySelector("#orderDialog"),
  orderTitle: document.querySelector("#orderTitle"),
  orderDetails: document.querySelector("#orderDetails"),
  orderStatus: document.querySelector("#orderStatus"),
  orderResults: document.querySelector("#orderResults"),
  orderClose: document.querySelector("#orderClose"),
  configurationPanel: document.querySelector("#configurationPanel"),
  configurationTemplate: document.querySelector("#configurationTemplate"),
  configurationForm: document.querySelector("#configurationForm"),
  configurationFields: document.querySelector("#configurationFields"),
  configurationReset: document.querySelector("#configurationReset"),
  configurationSave: document.querySelector("#configurationSave"),
  configurationName: document.querySelector("#configurationName"),
  configurationSaveButton: document.querySelector("#configurationSaveButton"),
  configurationVariants: document.querySelector("#configurationVariants"),
  configurationShowVariant: document.querySelector("#configurationShowVariant"),
  configurationMessage: document.querySelector("#configurationMessage"),
  configurationApiLink: document.querySelector("#configurationApiLink"),
  bomHistory: document.querySelector("#bomHistory"),

  bomModificationForm: document.querySelector("#bomModificationForm"),
  bomBaseInfo: document.querySelector("#bomBaseInfo"),
  bomBaseLabel: document.querySelector("#bomBaseLabel"),
  bomBaseLink: document.querySelector("#bomBaseLink"),

  bomCloneVersion: document.querySelector("#bomCloneVersion"),
  bomApproveVersion: document.querySelector("#bomApproveVersion"),
  bomNoteForm: document.querySelector("#bomNoteForm"),
  bomHistoryEntries: document.querySelector("#bomHistoryEntries"),

  bomDialog: document.querySelector("#bomDialog"),
  bomTitle: document.querySelector("#bomTitle"),
  bomClose: document.querySelector("#bomClose"),
  bomDescription: document.querySelector("#bomDescription"),
  bomControls: document.querySelector("#bomControls"),
  bomVersion: document.querySelector("#bomVersion"),
  bomQuantity: document.querySelector("#bomQuantity"),
  bomOpenTechnology: document.querySelector("#bomOpenTechnology"),
  bomStatus: document.querySelector("#bomStatus"),
  bomResults: document.querySelector("#bomResults"),
  bomAdmin: document.querySelector("#bomAdmin"),
  bomVersionForm: document.querySelector("#bomVersionForm"),
  bomReadOnly: document.querySelector("#bomReadOnly"),
  bomEditor: document.querySelector("#bomEditor"),
  bomEditorTitle: document.querySelector("#bomEditorTitle"),
  bomItemForm: document.querySelector("#bomItemForm"),
  bomItemFields: document.querySelector("#bomItemFields"),
  bomComponentSearch: document.querySelector("#bomComponentSearch"),
  bomFindComponent: document.querySelector("#bomFindComponent"),
  bomComponentProduct: document.querySelector("#bomComponentProduct"),
  bomComponentVersion: document.querySelector("#bomComponentVersion"),
  bomCreateComponentVersion: document.querySelector("#bomCreateComponentVersion"),
  bomUnit: document.querySelector("#bomUnit"),
  bomItemSave: document.querySelector("#bomItemSave"),
  bomItemCancel: document.querySelector("#bomItemCancel"),
  bomDirectItems: document.querySelector("#bomDirectItems"),

  statsTitle: document.querySelector("#statsTitle"),
  categoriesCount: document.querySelector("#categoriesCount"),
  productsCount: document.querySelector("#productsCount"),
  specsCount: document.querySelector("#specsCount"),
  categoryGrid: document.querySelector("#categoryGrid"),
  productGrid: document.querySelector("#productGrid"),
  emptyProducts: document.querySelector("#emptyProducts"),
  cartCounts: document.querySelectorAll(".cart-count"),
  cartItems: document.querySelector("#cartItems"),
  emptyCart: document.querySelector("#emptyCart"),
  cartTotal: document.querySelector("#cartTotal"),
  clearCartButton: document.querySelector("#clearCartButton"),
  checkoutButton: document.querySelector("#checkoutButton"),
  searchInput: document.querySelector("#searchInput"),
  categorySelect: document.querySelector("#categorySelect"),
  minPriceInput: document.querySelector("#minPriceInput"),
  maxPriceInput: document.querySelector("#maxPriceInput"),
  inStockInput: document.querySelector("#inStockInput"),
  specFilterSelect: document.querySelector("#specFilterSelect"),
  specOperatorSelect: document.querySelector("#specOperatorSelect"),
  specValueInput: document.querySelector("#specValueInput"),
  specEnumValueInput: document.querySelector("#specEnumValueInput"),
  sortSelect: document.querySelector("#sortSelect"),
  applyFiltersButton: document.querySelector("#applyFiltersButton"),
  resetFiltersButton: document.querySelector("#resetFiltersButton"),
  filterSummary: document.querySelector("#filterSummary"),
  productPagination: document.querySelector("#productPagination"),
  previousPageButton: document.querySelector("#previousPageButton"),
  nextPageButton: document.querySelector("#nextPageButton"),
  pageStatus: document.querySelector("#pageStatus"),
  pageSizeSelect: document.querySelector("#pageSizeSelect"),
  toast: document.querySelector("#toast"),
  parentCategorySelect: document.querySelector("#parentCategorySelect"),
  categoryQuantityUnitSelect: document.querySelector("#categoryQuantityUnitSelect"),
  copyFromParentButton: document.querySelector("#copyFromParentButton"),
  copyToDescendantsButton: document.querySelector("#copyToDescendantsButton"),
  productCategorySelect: document.querySelector("#productCategorySelect"),
  categoryForm: document.querySelector("#categoryForm"),
  productForm: document.querySelector("#productForm"),
  enumerationForm: document.querySelector("#enumerationForm"),
  enumValueForm: document.querySelector("#enumValueForm"),
  parameterForm: document.querySelector("#parameterForm"),
  adminForms: document.querySelector("#adminForms"),
  loginForm: document.querySelector("#loginForm"),
  logoutButton: document.querySelector("#logoutButton"),
  authStatus: document.querySelector("#authStatus"),
  adminMessage: document.querySelector("#adminMessage"),
  categoryFormTitle: document.querySelector("#categoryFormTitle"),
  productFormTitle: document.querySelector("#productFormTitle"),
  categorySubmitButton: document.querySelector("#categorySubmitButton"),
  productSubmitButton: document.querySelector("#productSubmitButton"),
  categoryCancelButton: document.querySelector("#categoryCancelButton"),
  productCancelButton: document.querySelector("#productCancelButton"),
  specRows: document.querySelector("#specRows"),
  enumValueEnumSelect: document.querySelector("#enumValueEnumSelect"),
  enumItemTypeSelect: document.querySelector("#enumItemTypeSelect"),
  enumValueTextWrap: document.querySelector("#enumValueTextWrap"),
  enumChildWrap: document.querySelector("#enumChildWrap"),
  enumChildSelect: document.querySelector("#enumChildSelect"),
  enumValuesList: document.querySelector("#enumValuesList"),
  parameterCategorySelect: document.querySelector("#parameterCategorySelect"),
  parameterTypeSelect: document.querySelector("#parameterTypeSelect"),
  parameterEnumWrap: document.querySelector("#parameterEnumWrap"),
  parameterEnumSelect: document.querySelector("#parameterEnumSelect"),
  parameterUnitWrap: document.querySelector("#parameterUnitWrap"),
  parameterUnitSelect: document.querySelector("#parameterUnitSelect"),
  categoryParametersList: document.querySelector("#categoryParametersList"),

  technologyDialog: document.querySelector("#technologyDialog"),
  technologyTitle: document.querySelector("#technologyTitle"),
  technologyClose: document.querySelector("#technologyClose"),
  technologyDescription: document.querySelector("#technologyDescription"),
  technologyControls: document.querySelector("#technologyControls"),
  technologyQuantity: document.querySelector("#technologyQuantity"),
  technologyStatus: document.querySelector("#technologyStatus"),
  technologyResults: document.querySelector("#technologyResults"),
  technologyRouteStatus: document.querySelector("#technologyRouteStatus"),
  technologyOperations: document.querySelector("#technologyOperations"),
  technologyOperationDetails: document.querySelector("#technologyOperationDetails"),
  technologyAdmin: document.querySelector("#technologyAdmin"),
  technologyTypicalSelect: document.querySelector("#technologyTypicalSelect"),
  technologyAssignTypical: document.querySelector("#technologyAssignTypical"),
  technologyRemoveTypical: document.querySelector("#technologyRemoveTypical"),
  technologyTypicalNote: document.querySelector("#technologyTypicalNote"),
  technologyOperationForm: document.querySelector("#technologyOperationForm"),
  technologyOperationFormTitle: document.querySelector("#technologyOperationFormTitle"),
  technologyProductionFields: document.querySelector("#technologyProductionFields"),
  technologyPurchaseFields: document.querySelector("#technologyPurchaseFields"),
  technologyResourceSearch: document.querySelector("#technologyResourceSearch"),
  technologyFindResource: document.querySelector("#technologyFindResource"),
  technologyResourceProduct: document.querySelector("#technologyResourceProduct"),
  technologyServiceSearch: document.querySelector("#technologyServiceSearch"),
  technologyFindService: document.querySelector("#technologyFindService"),
  technologyServiceProduct: document.querySelector("#technologyServiceProduct"),
  technologyOperationSave: document.querySelector("#technologyOperationSave"),
  technologyOperationCancel: document.querySelector("#technologyOperationCancel"),

  departmentForm: document.querySelector("#departmentForm"),
  departmentList: document.querySelector("#departmentList"),
  grcForm: document.querySelector("#grcForm"),
  grcDepartmentSelect: document.querySelector("#grcDepartmentSelect"),
  grcList: document.querySelector("#grcList"),
  professionForm: document.querySelector("#professionForm"),
  professionList: document.querySelector("#professionList"),
  rateForm: document.querySelector("#rateForm"),
  rateProfessionSelect: document.querySelector("#rateProfessionSelect"),
  rateQualificationSelect: document.querySelector("#rateQualificationSelect"),
  rateList: document.querySelector("#rateList"),
  operationClassForm: document.querySelector("#operationClassForm"),
  classParentSelect: document.querySelector("#classParentSelect"),
  operationClassList: document.querySelector("#operationClassList"),
  typicalProcessForm: document.querySelector("#typicalProcessForm"),
  typicalProcessList: document.querySelector("#typicalProcessList"),
  typicalProcessEditor: document.querySelector("#typicalProcessEditor"),
  typicalProcessEditorTitle: document.querySelector("#typicalProcessEditorTitle"),
  tpOperationForm: document.querySelector("#tpOperationForm"),
  tpClassSelect: document.querySelector("#tpClassSelect"),
  tpGrcSelect: document.querySelector("#tpGrcSelect"),
  tpProfessionSelect: document.querySelector("#tpProfessionSelect"),
  tpQualificationSelect: document.querySelector("#tpQualificationSelect"),
  tpParameterSelect: document.querySelector("#tpParameterSelect"),
  tpOperationList: document.querySelector("#tpOperationList"),
  tpResourceEditor: document.querySelector("#tpResourceEditor"),
  tpResourceForm: document.querySelector("#tpResourceForm"),
  tpResourceSearch: document.querySelector("#tpResourceSearch"),
  tpFindResource: document.querySelector("#tpFindResource"),
  tpResourceProduct: document.querySelector("#tpResourceProduct"),
  tpResourceUnitSelect: document.querySelector("#tpResourceUnitSelect"),
  tpResourceParameterSelect: document.querySelector("#tpResourceParameterSelect"),
  tpResourceList: document.querySelector("#tpResourceList"),
};

function loadCart() {
  try {
    const rawCart = localStorage.getItem("mispris-cart");
    if (!rawCart) {
      return {};
    }
    const parsed = JSON.parse(rawCart);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      return {};
    }
    return Object.fromEntries(
      Object.entries(parsed)
        .map(([productId, quantity]) => [productId, Number(quantity)])
        .filter(([, quantity]) => Number.isInteger(quantity) && quantity > 0),
    );
  } catch {
    return {};
  }
}

export function saveCart() {
  localStorage.setItem("mispris-cart", JSON.stringify(state.cart));
}

function loadAuth() {
  try {
    const rawAuth = localStorage.getItem("mispris-auth");
    if (!rawAuth) {
      return null;
    }
    const auth = JSON.parse(rawAuth);
    if (!auth?.accessToken || !auth?.role || !auth?.expiresAt) {
      return null;
    }
    if (Number(auth.expiresAt) <= Date.now()) {
      localStorage.removeItem("mispris-auth");
      return null;
    }
    return auth;
  } catch {
    return null;
  }
}

export function saveAuth(auth) {
  if (!auth) {
    localStorage.removeItem("mispris-auth");
    return;
  }
  localStorage.setItem("mispris-auth", JSON.stringify(auth));
}

export function isAdmin() {
  return state.auth?.role === "admin";
}
