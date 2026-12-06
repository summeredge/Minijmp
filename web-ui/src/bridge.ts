export type Cell = string | number | boolean | null
export type Dataset = { name: string; rows: number; columns: number }
export type Column = { name: string; dtype: string }
export type CsvOptions = { encoding: string; delimiter: string; header: boolean | null }
export type Block = { kind: 'text'; text: string } |
  { kind: 'table'; title: string; headers: string[]; display: string[][] }
export type Analysis = { report: Block[] }
export type Method = 'describe' | 't_test' | 'linear_fit'
export type ChartData = { x_label: string; y_label: string; x: number[]; y: number[] }

interface DesktopApi {
  datasets(): Promise<Dataset[]>
  open_project(): Promise<Dataset[] | null>
  save_project(): Promise<boolean>
  choose_import(): Promise<{ csv: CsvOptions | null } | null>
  import_file(options: CsvOptions | null): Promise<Dataset[]>
  export_dataset(name: string, format: string): Promise<boolean>
  schema(name: string): Promise<Column[]>
  page(name: string, row: number, rows: number, col: number, cols: number): Promise<Cell[][]>
  analyze(name: string, method: Method, columns: number[], target: number, alpha: number): Promise<Analysis>
  scatter(name: string, x: number, y: number): Promise<ChartData>
  export_report(name: string, method: Method, columns: number[], target: number, alpha: number): Promise<boolean>
  pi_config(): Promise<string>
  choose_pi_config(): Promise<string | null>
  import_pi(tags: string[], start: string, end: string, interval: string): Promise<Dataset[]>
}

declare global {
  interface Window {
    pywebview?: { api: DesktopApi }
  }
}

export async function desktop() {
  if (!window.pywebview?.api) {
    await new Promise<void>(resolve => window.addEventListener('pywebviewready', () => resolve(), { once: true }))
  }
  return window.pywebview!.api
}
