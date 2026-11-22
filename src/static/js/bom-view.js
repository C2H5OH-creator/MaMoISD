import { formatBomMoney, formatDecimal } from "./decimal.js";
import { escapeHtml } from "./utils.js";

export function bomResultsMarkup(tree, calculation, productionQuantity, prefix = "bom") {
  const totals = calculation ? `<div class="bom-totals">
    <div><span>Комплектующие</span><strong id="${prefix}ComponentsCost">${formatBomMoney(calculation.components_cost)}</strong></div>
    <div><span>Работы</span><strong id="${prefix}ServicesCost">${formatBomMoney(calculation.services_cost)}</strong></div>
    <div><span>Итого по составу</span><strong id="${prefix}TotalCost">${formatBomMoney(calculation.total_cost)}</strong></div>
  </div>` : '<p class="is-error">Сводный расчёт недоступен. Проверьте единицы измерения и состав.</p>';
  const treeRows = tree.map((row) => `<tr>
    <td class="bom-name" style="--bom-level:${Math.min(row.level - 1, 12)}"><strong>${escapeHtml(row.product.name)}</strong>
      <small>${escapeHtml(row.product.designation)} · уровень ${row.level} · норма ${formatDecimal(row.quantity)} на ${formatDecimal(row.for_quantity)}${row.product.product_kind === "service" ? " · услуга" : ""}${row.from_route ? " · из маршрута" : ""}</small></td>
    <td>${formatDecimal(row.calculated_quantity)}</td><td>${escapeHtml(row.unit.short_name)}</td>
    <td>${formatBomMoney(row.unit_price)}</td><td>${formatBomMoney(row.line_cost)}</td></tr>`).join("");
  const norms = (calculation?.items ?? []).map((row) => `<tr><td>${escapeHtml(row.product.name)}${row.is_stock_item ? "" : " · работа"}</td>
    <td>${formatDecimal(row.quantity)}</td><td>${escapeHtml(row.unit.short_name)}</td><td>${formatBomMoney(row.line_cost)}</td></tr>`).join("");
  return totals + (tree.length ? `
    <h3>Дерево состава</h3><p class="bom-help">Стоимость узла включает его компоненты. Общий итог учитывает только конечные позиции.</p>
    <div class="bom-table-wrap"><table id="${prefix}TreeTable"><caption>Состав на ${escapeHtml(formatDecimal(productionQuantity))} ед. выпуска</caption>
      <thead><tr><th>Изделие</th><th>Количество</th><th>Единица</th><th>Цена за единицу</th><th>Стоимость</th></tr></thead><tbody>${treeRows}</tbody></table></div>
    <h3>Сводные нормы</h3><div class="bom-table-wrap"><table id="${prefix}NormsTable"><caption>Потребность по всем путям состава</caption>
      <thead><tr><th>Компонент или работа</th><th>Количество</th><th>Единица</th><th>Стоимость</th></tr></thead><tbody>${norms}</tbody></table></div>` :
    '<p class="empty">Спецификация пока не заполнена. Цена каталога указана отдельно от стоимости состава.</p>');
}
