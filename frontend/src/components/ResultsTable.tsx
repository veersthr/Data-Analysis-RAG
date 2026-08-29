interface ResultsTableProps {
  results: Record<string, unknown>[];
}

const MAX_VISIBLE_ROWS = 20;

function formatCell(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "number") return value.toLocaleString();
  return String(value);
}

export function ResultsTable({ results }: ResultsTableProps) {
  if (results.length === 0) return null;

  const columns = Object.keys(results[0]);
  const visibleRows = results.slice(0, MAX_VISIBLE_ROWS);

  return (
    <div className="overflow-x-auto rounded-lg border border-base-200">
      <table className="w-full text-xs">
        <thead>
          <tr className="border-b border-base-200 bg-base-50">
            {columns.map((col) => (
              <th
                key={col}
                className="whitespace-nowrap px-3 py-2 text-left font-medium text-base-600"
              >
                {col}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {visibleRows.map((row, i) => (
            <tr key={i} className="border-b border-base-100 last:border-0 even:bg-base-50/50">
              {columns.map((col) => (
                <td key={col} className="whitespace-nowrap px-3 py-2 text-base-700">
                  {formatCell(row[col])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {results.length > MAX_VISIBLE_ROWS && (
        <div className="border-t border-base-200 px-3 py-1.5 text-xs text-base-400">
          Showing {MAX_VISIBLE_ROWS} of {results.length} rows
        </div>
      )}
    </div>
  );
}
