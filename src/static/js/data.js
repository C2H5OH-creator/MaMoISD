import { fetchJson } from "./api.js";
import { normalizeCart, renderCart } from "./cart.js";
import {
  renderCategories,
  renderCategoryParametersList,
  renderEnumerationControls,
  renderFilters,
  renderProducts,
  renderStats,
} from "./catalog.js";
import { state } from "./state.js";

async function loadEnumerationData() {
  try {
    const enumerations = await fetchJson("/database/enumerations");
    const enumDetails = await Promise.all(
      enumerations.map((enumeration) => fetchJson(`/database/enumerations/${enumeration.id}`)),
    );
    const values = {};
    for (const enumeration of enumDetails) {
      for (const item of enumeration.values ?? []) {
        if (item.item_type === "value" && item.value !== null) {
          values[String(item.id)] = item.value;
        } else if (item.item_type === "enum" && item.child_name !== null) {
          values[String(item.id)] = item.child_name;
        }
      }
    }
    return {
      enumerations,
      details: enumDetails,
      values,
    };
  } catch {
    return {
      enumerations: [],
      details: [],
      values: {},
    };
  }
}

export async function loadData() {
  const [categories, products, enumData, measurementUnits] = await Promise.all([
    fetchJson("/database/categories"),
    fetchJson("/database/products"),
    loadEnumerationData(),
    fetchJson("/database/measurement-units"),
  ]);

  state.categories = categories;
  state.measurementUnits = measurementUnits;
  state.products = products;
  state.enumerations = enumData.enumerations;
  state.enumerationDetails = enumData.details;
  state.enumValues = enumData.values;
  normalizeCart();

  renderStats();
  renderFilters();
  renderCategories();
  renderEnumerationControls();
  await renderCategoryParametersList();
  renderProducts();
  renderCart();
}
