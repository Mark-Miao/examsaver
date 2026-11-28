import {
  BarChart3,
  CheckCircle2,
  LineChart,
  Loader2,
  Shapes,
  Sigma,
  Wrench,
  X,
  XCircle,
} from 'lucide-react'
import { useState } from 'react'
import { renderChart, renderDiagram, renderFunctionPlot, symbolicCheck } from '../api'
import type { Asset, SymbolicCheck } from '../types'
import { ImageCard } from './ImageCard'

interface Props {
  open: boolean
  onClose: () => void
}

const DIAGRAM_DEFAULTS: Record<string, string> = {
  geometry: JSON.stringify(
    {
      points: { A: [0, 0], B: [4, 0], C: [0, 3] },
      segments: [
        ['A', 'B'],
        ['B', 'C'],
        ['C', 'A'],
      ],
      angles: [{ points: ['B', 'A', 'C'], label: '90°' }],
    },
    null,
    2,
  ),
  free_body: JSON.stringify(
    {
      body: { width: 3, height: 1.2, label: 'm' },
      forces: [
        { label: 'G', angle: -90, magnitude: 10 },
        { label: 'N', angle: 90, magnitude: 10 },
        { label: 'F', angle: 0, magnitude: 6 },
      ],
    },
    null,
    2,
  ),
  circuit: JSON.stringify(
    {
      components: [
        { type: 'battery', value: '6 V' },
        { type: 'resistor', value: '2 Ω' },
        { type: 'lamp', value: 'L' },
      ],
    },
    null,
    2,
  ),
  molecule: JSON.stringify({ smiles: 'CCO' }, null, 2),
}

const DEFAULT_CSV = `Category,Control,Treatment
Baseline,0.72,0.78
Intervention,0.81,0.89
Follow-up,0.79,0.91`

function parseVariables(raw: string): Record<string, unknown> {
  const text = raw.trim()
  if (!text) return { x: { real: true } }
  if (text.startsWith('{')) {
    try {
      return JSON.parse(text)
    } catch {
      return { x: { real: true } }
    }
  }
  const result: Record<string, unknown> = {}
  for (const name of text.split(/[,，\s]+/).filter(Boolean)) {
    result[name] = { real: true }
  }
  return result
}

export function ToolsModal({ open, onClose }: Props) {
  const [tab, setTab] = useState<'symbolic' | 'function' | 'diagram' | 'chart'>('symbolic')
  const [expression, setExpression] = useState('x**2 - 1')
  const [expected, setExpected] = useState('(x-1)*(x+1)')
  const [variables, setVariables] = useState('x')
  const [check, setCheck] = useState<SymbolicCheck | null>(null)
  const [checking, setChecking] = useState(false)
  const [csv, setCsv] = useState(DEFAULT_CSV)
  const [chartType, setChartType] = useState('bar')
  const [xColumn, setXColumn] = useState('Category')
  const [yColumns, setYColumns] = useState('Control,Treatment')
  const [chartTitle, setChartTitle] = useState('学习数据对比')
  const [chartAsset, setChartAsset] = useState<Asset | null>(null)
  const [chartInfo, setChartInfo] = useState<{ chart_type: string; font_family: string } | null>(null)
  const [charting, setCharting] = useState(false)
  const [functionExpression, setFunctionExpression] = useState('sin(x)')
  const [functionMin, setFunctionMin] = useState(-6.28)
  const [functionMax, setFunctionMax] = useState(6.28)
  const [functionTitle, setFunctionTitle] = useState('正弦函数')
  const [functionAsset, setFunctionAsset] = useState<Asset | null>(null)
  const [functioning, setFunctioning] = useState(false)
  const [diagramKind, setDiagramKind] = useState('geometry')
  const [diagramSpec, setDiagramSpec] = useState(DIAGRAM_DEFAULTS.geometry)
  const [diagramTitle, setDiagramTitle] = useState('几何图')
  const [diagramAsset, setDiagramAsset] = useState<Asset | null>(null)
  const [diagramming, setDiagramming] = useState(false)
  const [notice, setNotice] = useState<{ kind: 'error' | 'ok'; text: string } | null>(null)

  if (!open) return null

  const handleCheck = async () => {
    setChecking(true)
    setNotice(null)
    setCheck(null)
    try {
      const result = await symbolicCheck({
        expression,
        expected,
        variables: parseVariables(variables),
      })
      setCheck(result.check)
    } catch (error) {
      setNotice({ kind: 'error', text: error instanceof Error ? error.message : '验算失败' })
    } finally {
      setChecking(false)
    }
  }

  const handleFunction = async () => {
    setFunctioning(true)
    setNotice(null)
    setFunctionAsset(null)
    try {
      const result = await renderFunctionPlot({
        expression: functionExpression,
        x_min: functionMin,
        x_max: functionMax,
        title: functionTitle,
      })
      setFunctionAsset(result.asset)
    } catch (error) {
      setNotice({ kind: 'error', text: error instanceof Error ? error.message : '函数图生成失败' })
    } finally {
      setFunctioning(false)
    }
  }

  const handleDiagram = async () => {
    setDiagramming(true)
    setNotice(null)
    setDiagramAsset(null)
    try {
      let parsed: Record<string, unknown>
      try {
        parsed = JSON.parse(diagramSpec)
      } catch {
        throw new Error('图示 spec 不是有效 JSON')
      }
      const result = await renderDiagram({
        kind: diagramKind,
        spec: parsed,
        title: diagramTitle || undefined,
      })
      setDiagramAsset(result.asset)
    } catch (error) {
      setNotice({ kind: 'error', text: error instanceof Error ? error.message : '图示生成失败' })
    } finally {
      setDiagramming(false)
    }
  }

  const handleChart = async () => {
    setCharting(true)
    setNotice(null)
    setChartAsset(null)
    setChartInfo(null)
    try {
      const result = await renderChart({
        csv,
        options: {
          chart_type: chartType,
          x_column: xColumn,
          y_columns: yColumns,
          title: chartTitle,
        },
      })
      setChartAsset(result.asset)
      setChartInfo({ chart_type: result.chart_type, font_family: result.font_family })
    } catch (error) {
      setNotice({ kind: 'error', text: error instanceof Error ? error.message : '图表生成失败' })
    } finally {
      setCharting(false)
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="settings-modal tools-modal" onClick={(event) => event.stopPropagation()}>
        <div className="settings-header">
          <div>
            <h2>
              <Wrench size={18} /> 本地工具
            </h2>
            <p>符号验算和图表都在本机执行，不经过模型。</p>
          </div>
          <button type="button" className="icon-button" onClick={onClose} aria-label="关闭">
            <X size={19} />
          </button>
        </div>

        <div className="tool-tabs">
          <button
            type="button"
            className={tab === 'symbolic' ? 'active' : ''}
            onClick={() => setTab('symbolic')}
          >
            <Sigma size={15} /> 符号验算
          </button>
          <button
            type="button"
            className={tab === 'function' ? 'active' : ''}
            onClick={() => setTab('function')}
          >
            <LineChart size={15} /> 函数图
          </button>
          <button
            type="button"
            className={tab === 'diagram' ? 'active' : ''}
            onClick={() => setTab('diagram')}
          >
            <Shapes size={15} /> 图示
          </button>
          <button
            type="button"
            className={tab === 'chart' ? 'active' : ''}
            onClick={() => setTab('chart')}
          >
            <BarChart3 size={15} /> 数据图表
          </button>
        </div>

        <div className="settings-body">
          {tab === 'symbolic' ? (
            <>
              <p className="section-help">
                比较两个表达式是否等价。变量用逗号分隔，例如 <code>x,y</code>；也可以输入 JSON。
              </p>
              <label className="field">
                <span>表达式 A</span>
                <input value={expression} onChange={(event) => setExpression(event.target.value)} />
              </label>
              <label className="field">
                <span>表达式 B</span>
                <input value={expected} onChange={(event) => setExpected(event.target.value)} />
              </label>
              <label className="field">
                <span>变量</span>
                <input value={variables} onChange={(event) => setVariables(event.target.value)} />
              </label>
              <button
                type="button"
                className="primary-button"
                onClick={handleCheck}
                disabled={checking || !expression.trim() || !expected.trim()}
              >
                {checking ? <Loader2 size={15} className="spin" /> : <Sigma size={15} />}
                检查是否等价
              </button>

              {check && (
                <div className="tool-result">
                  <div className={`result-badge ${check.equivalent === true ? 'ok' : check.equivalent === false ? 'bad' : 'unknown'}`}>
                    {check.equivalent === true ? (
                      <>
                        <CheckCircle2 size={15} /> 两个表达式等价
                      </>
                    ) : check.equivalent === false ? (
                      <>
                        <XCircle size={15} /> 无法证明等价
                      </>
                    ) : (
                      '无法判定'
                    )}
                  </div>
                  <p>
                    化简结果：<code>{check.result}</code>
                  </p>
                  {check.latex && <p className="latex-preview">LaTeX：{check.latex}</p>}
                  {check.warnings.length > 0 && (
                    <ul className="tool-warnings">
                      {check.warnings.map((warning) => (
                        <li key={warning}>{warning}</li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </>
          ) : tab === 'function' ? (
            <>
              <p className="section-help">
                用 SymPy 在本地绘制函数图，输出 SVG。表达式使用 Python/SymPy 语法，例如 sin(x)、x**2、exp(-x)。
              </p>
              <label className="field">
                <span>函数表达式</span>
                <input
                  value={functionExpression}
                  onChange={(event) => setFunctionExpression(event.target.value)}
                  placeholder="sin(x)"
                />
              </label>
              <div className="field-grid">
                <label className="field">
                  <span>x 最小值</span>
                  <input
                    type="number"
                    step="0.01"
                    value={functionMin}
                    onChange={(event) => setFunctionMin(Number(event.target.value))}
                  />
                </label>
                <label className="field">
                  <span>x 最大值</span>
                  <input
                    type="number"
                    step="0.01"
                    value={functionMax}
                    onChange={(event) => setFunctionMax(Number(event.target.value))}
                  />
                </label>
              </div>
              <label className="field">
                <span>标题</span>
                <input
                  value={functionTitle}
                  onChange={(event) => setFunctionTitle(event.target.value)}
                />
              </label>
              <button
                type="button"
                className="primary-button"
                onClick={handleFunction}
                disabled={functioning || !functionExpression.trim()}
              >
                {functioning ? <Loader2 size={15} className="spin" /> : <LineChart size={15} />}
                生成函数图
              </button>
              {functionAsset && (
                <div className="tool-chart-preview">
                  <ImageCard
                    asset={functionAsset}
                    onOpen={(asset) => window.open(asset.url, '_blank', 'noopener')}
                  />
                </div>
              )}
            </>
          ) : tab === 'diagram' ? (
            <>
              <p className="section-help">
                结构化 JSON 生成本地 SVG：几何图、受力图、串联电路、分子结构（SMILES）。
              </p>
              <div className="field-grid">
                <label className="field">
                  <span>图示类型</span>
                  <select
                    value={diagramKind}
                    onChange={(event) => {
                      const kind = event.target.value
                      setDiagramKind(kind)
                      setDiagramSpec(DIAGRAM_DEFAULTS[kind] || '{}')
                      setDiagramTitle(
                        kind === 'geometry'
                          ? '几何图'
                          : kind === 'free_body'
                            ? '受力图'
                            : kind === 'circuit'
                              ? '串联电路图'
                              : '分子结构',
                      )
                      setDiagramAsset(null)
                    }}
                  >
                    <option value="geometry">几何图</option>
                    <option value="free_body">受力图</option>
                    <option value="circuit">串联电路</option>
                    <option value="molecule">分子结构</option>
                  </select>
                </label>
                <label className="field">
                  <span>标题</span>
                  <input
                    value={diagramTitle}
                    onChange={(event) => setDiagramTitle(event.target.value)}
                  />
                </label>
              </div>
              <label className="field">
                <span>JSON spec</span>
                <textarea
                  className="tool-textarea"
                  rows={10}
                  value={diagramSpec}
                  onChange={(event) => setDiagramSpec(event.target.value)}
                />
              </label>
              <button
                type="button"
                className="primary-button"
                onClick={handleDiagram}
                disabled={diagramming || !diagramSpec.trim()}
              >
                {diagramming ? <Loader2 size={15} className="spin" /> : <Shapes size={15} />}
                生成图示
              </button>
              {diagramAsset && (
                <div className="tool-chart-preview">
                  <ImageCard
                    asset={diagramAsset}
                    onOpen={(asset) => window.open(asset.url, '_blank', 'noopener')}
                  />
                </div>
              )}
            </>
          ) : (
            <>
              <p className="section-help">
                粘贴 CSV，生成学术风格 PNG。首行是表头；图表在本地渲染并保存到图片缓存。
              </p>
              <label className="field">
                <span>CSV 数据</span>
                <textarea
                  className="tool-textarea"
                  value={csv}
                  onChange={(event) => setCsv(event.target.value)}
                  rows={7}
                />
              </label>
              <div className="field-grid">
                <label className="field">
                  <span>图表类型</span>
                  <select value={chartType} onChange={(event) => setChartType(event.target.value)}>
                    <option value="bar">柱状图</option>
                    <option value="line">折线图</option>
                    <option value="scatter">散点图</option>
                    <option value="pie">饼图</option>
                  </select>
                </label>
                <label className="field">
                  <span>X 列</span>
                  <input value={xColumn} onChange={(event) => setXColumn(event.target.value)} />
                </label>
              </div>
              <div className="field-grid">
                <label className="field">
                  <span>Y 列（逗号分隔）</span>
                  <input value={yColumns} onChange={(event) => setYColumns(event.target.value)} />
                </label>
                <label className="field">
                  <span>标题</span>
                  <input value={chartTitle} onChange={(event) => setChartTitle(event.target.value)} />
                </label>
              </div>
              <button
                type="button"
                className="primary-button"
                onClick={handleChart}
                disabled={charting || !csv.trim()}
              >
                {charting ? <Loader2 size={15} className="spin" /> : <BarChart3 size={15} />}
                生成图表
              </button>

              {chartAsset && (
                <div className="tool-chart-preview">
                  <ImageCard asset={chartAsset} onOpen={(asset) => window.open(asset.url, '_blank', 'noopener')} />
                  {chartInfo && (
                    <p className="field-note">
                      {chartInfo.chart_type} · {chartInfo.font_family}
                    </p>
                  )}
                </div>
              )}
            </>
          )}

          {notice && (
            <div className={`notice ${notice.kind}`}>
              {notice.kind === 'ok' ? <CheckCircle2 size={15} /> : <XCircle size={15} />}
              {notice.text}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
