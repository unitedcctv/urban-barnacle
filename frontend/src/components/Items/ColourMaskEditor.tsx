import {
  Box,
  Button,
  Checkbox,
  Grid,
  Input,
  Select,
  Stack,
  Text,
  Wrap,
} from "@chakra-ui/react"
import { type PointerEvent, useEffect, useId, useRef, useState } from "react"
import {
  type Draft,
  type Point,
  type RecipeOutput,
  type Region,
  colourPickersReadAsset,
} from "../../client"

const tools = [
  "Sample colour",
  "Top boundary",
  "Outline",
  "Sample logo",
  "Paint region",
  "Keep original",
  "Protect detail",
  "Pan",
]
const inks = [
  "#00cbee",
  "#ff5d36",
  "#c4ff32",
  "#ff67cc",
  "#ffc000",
  "#0081ff",
  "#cf97ff",
  "#00ff92",
]
const clamp = (v: number) => Math.max(0, Math.min(1, v))

function useAsset(item_id: string, asset_id?: string) {
  const [url, setUrl] = useState("")
  useEffect(() => {
    setUrl("")
    if (!asset_id) return
    let active = true
    let local = ""
    colourPickersReadAsset({
      path: { item_id, asset_id },
      parseAs: "blob",
      throwOnError: true,
    })
      .then((blob) => {
        if (active) {
          local = URL.createObjectURL(blob as Blob)
          setUrl(local)
        }
      })
      .catch(() => {
        if (active) setUrl("error")
      })
    return () => {
      active = false
      if (local) URL.revokeObjectURL(local)
    }
  }, [item_id, asset_id])
  return url
}

export default function ColourMaskEditor({
  itemId,
  draft,
  recipe,
  region,
  change,
  edit,
}: {
  itemId: string
  draft: Draft
  recipe: RecipeOutput
  region: Region
  change: (patch: Partial<RecipeOutput>) => void
  edit: (patch: Partial<Region>) => void
}) {
  const [tool, setTool] = useState(
    draft.source.needs_outline ? "Outline" : "Sample colour",
  )
  const [zoom, setZoom] = useState(1)
  const [radius, setRadius] = useState(0.025)
  const [overlay, setOverlay] = useState("region")
  const [drag, setDrag] = useState<Point[]>([])
  const start = useRef<number | null>(null)
  const id = useId().replace(/:/g, "")
  const { width: w, height: h } = draft.source
  const source = useAsset(itemId, draft.source.asset.id)
  const layer = useAsset(
    itemId,
    overlay === "region"
      ? draft.generated?.masks[region.id]?.id
      : overlay === "fixed"
        ? draft.generated?.fixed.id
        : undefined,
  )
  const boundary = recipe.boundary ?? [0.16, 0.2, 0.16]
  const bounds = recipe.logo_bounds ?? [0.28, 0.02, 0.72, 0.12]
  const outline = recipe.foreground ?? []
  const samples = region.samples ?? []
  const logos = recipe.logo_samples ?? []
  const strokes = recipe.strokes ?? []
  const ink = (target: string) =>
    inks[recipe.regions.findIndex((r) => r.id === target)] ??
    (target === "protect" ? "#fff" : "#222")
  const points = (list: Point[]) =>
    list.map((p) => `${p.x * w},${p.y * h}`).join(" ")
  const position = (e: PointerEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect()
    return {
      x: clamp((e.clientX - rect.left) / rect.width),
      y: clamp((e.clientY - rect.top) / rect.height),
    }
  }
  const curve = [...boundary] as [number, number, number]
  if (tool === "Top boundary" && start.current !== null && drag.length)
    curve[start.current] = drag[drag.length - 1].y
  const [left, mid, right] = curve
  const brush =
    tool === "Paint region" ||
    tool === "Keep original" ||
    tool === "Protect detail"
  const target =
    tool === "Keep original"
      ? "fixed"
      : tool === "Protect detail"
        ? "protect"
        : region.id
  const finish = (e: PointerEvent<SVGSVGElement>) => {
    if (start.current === null) return
    const p = position(e)
    const handle = start.current
    start.current = null
    setDrag([])
    if (tool === "Top boundary") {
      curve[handle] = p.y
      change({ boundary: curve })
    } else if (tool === "Outline" && outline.length < 100)
      change({ foreground: [...outline, p] })
    else if (tool === "Sample colour" && samples.length < 20)
      edit({ samples: [...samples, p], fill_zone: false })
    else if (tool === "Sample logo" && logos.length < 20)
      change({ logo_samples: [...logos, p] })
    else if (brush)
      change({
        strokes: [
          ...strokes,
          { points: [...drag.slice(0, 499), p], target, radius },
        ],
      })
  }
  return (
    <Stack spacing={3}>
      <Grid templateColumns="2fr 1fr" gap={2}>
        <Select
          aria-label="Editing tool"
          value={tool}
          onChange={(e) => setTool(e.target.value)}
        >
          {tools.map((t) => (
            <option key={t}>{t}</option>
          ))}
        </Select>
        <Select
          aria-label="Zoom"
          value={zoom}
          onChange={(e) => setZoom(Number(e.target.value))}
        >
          {[1, 1.5, 2, 3, 4].map((z) => (
            <option key={z} value={z}>
              {z}×
            </option>
          ))}
        </Select>
      </Grid>
      <Text fontSize="sm">
        {tool === "Pan"
          ? "Swipe or scroll to move around the magnified photo."
          : tool === "Top boundary"
            ? "Drag at the left, centre or right edge to follow the rim."
            : tool === "Outline"
              ? "Tap around the stool in order. At least three points are needed."
              : tool === "Sample logo"
                ? "Tap the logo pigment. Only matches inside the white rectangle are protected."
                : brush
                  ? "Drag to correct the mask. Keep original also clears protection."
                  : `Tap ${region.label} on the photo. Sample highlights and shadows as needed.`}
      </Text>
      {source === "error" || layer === "error" ? (
        <Text role="alert">
          Could not load the editing image. Save your draft and reload.
        </Text>
      ) : !source ? (
        <Text>Loading photo…</Text>
      ) : (
        <Box overflow="auto" maxH="65vh" bg="#333b40" borderRadius="md">
          <Box
            width={`min(${zoom * 100}%, ${(65 * zoom * w) / h}vh)`}
            mx="auto"
          >
            <svg
              viewBox={`0 0 ${w} ${h}`}
              aria-label="Mask editing photo"
              role="img"
              style={{
                display: "block",
                width: "100%",
                touchAction: tool === "Pan" ? "auto" : "none",
                cursor: "crosshair",
              }}
              onPointerDown={(e) => {
                if (!e.isPrimary) return
                e.currentTarget.setPointerCapture(e.pointerId)
                const p = position(e)
                start.current = Math.round(p.x * 2)
                setDrag([p])
              }}
              onPointerMove={(e) => {
                if (start.current === null || !e.isPrimary) return
                const p = position(e)
                setDrag((old) =>
                  !brush
                    ? [p]
                    : old.length < 499
                      ? [...old, p]
                      : old.filter((_, i) => i % 2 === 0).concat(p),
                )
              }}
              onPointerCancel={() => {
                start.current = null
                setDrag([])
              }}
              onPointerUp={(e) => {
                if (e.isPrimary) finish(e)
              }}
            >
              <title>Mark the source photograph</title>
              <image href={source} width={w} height={h} />
              {layer && (
                <>
                  <mask id={id} style={{ maskType: "alpha" }}>
                    <image href={layer} width={w} height={h} />
                  </mask>
                  <rect
                    width={w}
                    height={h}
                    fill={overlay === "fixed" ? "#f08cff" : ink(region.id)}
                    opacity=".65"
                    mask={`url(#${id})`}
                  />
                </>
              )}
              <polygon
                points={points(outline)}
                fill="none"
                stroke="#ffcb33"
                strokeWidth={w * 0.005}
              />
              <path
                d={`M0 ${left * h} Q${w / 2} ${
                  (2 * mid - (left + right) / 2) * h
                } ${w} ${right * h}`}
                stroke="white"
                strokeDasharray="6 3"
                strokeWidth={w * 0.004}
                fill="none"
              />
              {curve.map((y, i) => (
                <circle
                  key={i}
                  cx={(i * w) / 2}
                  cy={y * h}
                  r={w * 0.014}
                  fill="#ffcb33"
                  stroke="#222"
                />
              ))}
              <rect
                x={bounds[0] * w}
                y={bounds[1] * h}
                width={(bounds[2] - bounds[0]) * w}
                height={(bounds[3] - bounds[1]) * h}
                fill="none"
                stroke="white"
              />
              {[...samples, ...logos, ...outline].map((p, i) => (
                <circle
                  key={i}
                  cx={p.x * w}
                  cy={p.y * h}
                  r={w * 0.01}
                  fill={i < samples.length ? ink(region.id) : "white"}
                  stroke="black"
                />
              ))}
              {[
                ...strokes,
                ...(brush && drag.length
                  ? [{ points: drag, radius, target }]
                  : []),
              ].map((s, i) => (
                <polyline
                  key={i}
                  points={points([s.points[0], ...s.points])}
                  fill="none"
                  stroke={ink(s.target)}
                  strokeOpacity=".65"
                  strokeWidth={2 * s.radius * Math.min(w, h)}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              ))}
            </svg>
          </Box>
        </Box>
      )}
      <Select
        aria-label="Generated overlay"
        value={overlay}
        onChange={(e) => setOverlay(e.target.value)}
      >
        <option value="region">Last generated · {region.label}</option>
        <option value="fixed">Last generated · fixed details</option>
        <option value="none">Photo only</option>
      </Select>
      {brush && (
        <label>
          Brush radius{" "}
          <input
            type="range"
            min=".002"
            max=".15"
            step=".001"
            value={radius}
            onChange={(e) => setRadius(+e.target.value)}
          />
        </label>
      )}
      <Wrap>
        <Button size="sm" onClick={() => edit({ samples: [] })}>
          Clear samples ({samples.length})
        </Button>
        <Button size="sm" onClick={() => change({ foreground: [] })}>
          Clear outline ({outline.length})
        </Button>
        <Button size="sm" onClick={() => change({ logo_samples: [] })}>
          Clear logo ({logos.length})
        </Button>
      </Wrap>
      <details open={tool === "Top boundary" || tool === "Sample logo"}>
        <summary>Rim & logo position (%)</summary>
        {(
          [
            ["boundary", boundary, ["Left", "Centre", "Right"]],
            [
              "logo_bounds",
              bounds,
              ["Logo left", "Logo top", "Logo right", "Logo bottom"],
            ],
          ] as const
        ).map(([name, list, labels]) => (
          <Grid
            key={name}
            templateColumns={`repeat(${list.length},1fr)`}
            gap={2}
          >
            {labels.map((label, i) => (
              <label key={label}>
                {label}
                <Input
                  size="sm"
                  type="number"
                  min={0}
                  max={100}
                  step=".1"
                  value={+(list[i] * 100).toFixed(2)}
                  onChange={(e) =>
                    change({
                      [name]: list.map((v, j) =>
                        i === j ? clamp(+e.target.value / 100) : v,
                      ),
                    })
                  }
                />
              </label>
            ))}
          </Grid>
        ))}
        <label>
          Logo tolerance{" "}
          <input
            type="range"
            min=".01"
            max="1"
            step=".01"
            value={recipe.logo_tolerance ?? 0.22}
            onChange={(e) => change({ logo_tolerance: +e.target.value })}
          />
        </label>
      </details>
      <Checkbox
        isChecked={!!recipe.logo_reviewed}
        onChange={(e) => change({ logo_reviewed: e.target.checked })}
      >
        I checked the logo and fixed details
      </Checkbox>
    </Stack>
  )
}
