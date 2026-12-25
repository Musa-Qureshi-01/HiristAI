"use client";

import * as echarts from "echarts/core";
import { BarChart, FunnelChart, LineChart } from "echarts/charts";
import {
  GridComponent,
  LegendComponent,
  TitleComponent,
  TooltipComponent,
} from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import { useEffect, useRef, useState } from "react";

echarts.use([
  BarChart,
  FunnelChart,
  LineChart,
  GridComponent,
  LegendComponent,
  TitleComponent,
  TooltipComponent,
  CanvasRenderer,
]);

export type ChartSeriesRow = Record<string, string | number | null | undefined>;

export function EChartBox({
  title,
  caption,
  option,
  height = 280,
  tableColumns,
  tableRows,
}: {
  title: string;
  caption: string;
  option: echarts.EChartsCoreOption;
  height?: number;
  tableColumns?: string[];
  tableRows?: ChartSeriesRow[];
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);
  const [showTable, setShowTable] = useState(false);

  useEffect(() => {
    const el = containerRef.current;
    if (showTable||!el) return;
    const chart = echarts.init(el, undefined, { renderer: "canvas" });
    chartRef.current = chart;
    chart.setOption(option, true);

    const observer = new ResizeObserver(() => {
      chart.resize();
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
      chart.dispose();
      chartRef.current = null;
    };
  }, [option,showTable]);

  return (
    <figure className="relative min-w-0 max-w-full rounded-xl border border-border bg-card p-5">
      <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-base font-semibold text-foreground">{title}</h3>
          <figcaption className="text-xs text-muted-foreground">{caption}</figcaption>
        </div>
        {tableColumns && tableRows && tableRows.length > 0 && (
          <button
            type="button"
            onClick={() => setShowTable((prev) => !prev)}
            className="rounded-md border border-border px-2.5 py-1 text-xs font-medium text-muted-foreground hover:text-foreground"
          >
            {showTable ? "Chart view" : "Data table"}
          </button>
        )}
      </div>

      {showTable && tableColumns && tableRows ? (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-border text-muted-foreground">
                {tableColumns.map((col) => (
                  <th key={col} className="py-2 pr-3 font-medium">
                    {col}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {tableRows.map((row, idx) => (
                <tr key={idx} className="border-b border-border/50 last:border-0">
                  {tableColumns.map((col) => (
                    <td key={col} className="py-2 pr-3 text-foreground">
                      {row[col] ?? "—"}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <>
          <div
            ref={containerRef}
            style={{ height }}
            role="img"
            aria-label={`${title}. ${caption}`}
            className="w-full min-w-0 max-w-full"
          />
          {tableColumns && tableRows && tableRows.length > 0 && (
            <div className="sr-only"><table>
              <caption>{title}</caption>
              <thead>
                <tr>
                  {tableColumns.map((col) => (
                    <th key={col}>{col}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {tableRows.map((row, idx) => (
                  <tr key={idx}>
                    {tableColumns.map((col) => (
                      <td key={col}>{row[col] ?? ""}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table></div>
          )}
        </>
      )}
    </figure>
  );
}
