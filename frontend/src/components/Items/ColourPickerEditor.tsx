import {
  Alert,
  Box,
  Button,
  Checkbox,
  Grid,
  Heading,
  Input,
  Select,
  Stack,
  Text,
  Wrap,
} from "@chakra-ui/react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useBlocker } from "@tanstack/react-router"
import { useState } from "react"
import {
  type DraftResponse,
  type RecipeOutput,
  type Region,
  colourPickersGenerate,
  colourPickersPublish,
  colourPickersRemove,
  colourPickersSelectSource,
  colourPickersUnpublish,
  colourPickersUpdateDraft,
  colourPickersUploadSource,
  filamentsReadStoolPalette,
  imagesGetItemImages,
} from "../../client"
import ColourMaskEditor from "./ColourMaskEditor"
import StoolColourPicker from "./StoolColourPicker"
import { draftPreview } from "./colourPicker"

function geometry(recipe: RecipeOutput) {
  return JSON.stringify({
    ...recipe,
    logo_reviewed: false,
    regions: recipe.regions.map(
      ({ id, zone, fill_zone, samples, tolerance }) => ({
        id,
        zone,
        fill_zone,
        samples,
        tolerance,
      }),
    ),
  })
}

export default function ColourPickerEditor({
  itemId,
  initial,
}: { itemId: string; initial: DraftResponse }) {
  const client = useQueryClient()
  const path = { item_id: itemId }
  const options = { path, throwOnError: true } as const
  const [state, setState] = useState(initial)
  const [local, setLocal] = useState<RecipeOutput>()
  const [past, setPast] = useState<RecipeOutput[]>([])
  const [future, setFuture] = useState<RecipeOutput[]>([])
  const [active, setActive] = useState("")
  const [busy, setBusy] = useState("")
  const [error, setError] = useState("")
  const [gallery, setGallery] = useState("")
  const [ready, setReady] = useState(false)
  const images = useQuery({
    queryKey: ["picker-images", itemId],
    queryFn: () => imagesGetItemImages(options),
  })
  const palette = useQuery({
    queryKey: ["stool-palette"],
    queryFn: () => filamentsReadStoolPalette({ throwOnError: true }),
  })
  const { draft, published, revision = 0 } = state
  const recipe = local ?? draft?.recipe
  const dirty =
    !!local && JSON.stringify(local) !== JSON.stringify(draft?.recipe)
  useBlocker({
    disabled: !dirty && !busy,
    enableBeforeUnload: true,
    shouldBlockFn: () =>
      !!busy || !window.confirm("Discard unsaved colour edits?"),
  })
  const regions = recipe?.regions ?? []
  const region = regions.find((r) => r.id === active) ?? regions[0]
  const current =
    draft &&
    recipe &&
    state.generated_is_current &&
    geometry(recipe) === geometry(draft.recipe)
  const preview = current
    ? draftPreview(draft, recipe, palette.data ?? [])
    : undefined
  const choices = (r: Region) =>
    (palette.data ?? []).filter(
      (c) => r.palette_mode !== "selected" || r.filament_ids?.includes(c.id),
    )
  const valid = regions.every(
    (r) =>
      r.label.trim() &&
      choices(r).some((c) => c.id === r.default_filament_id) &&
      (draft?.generated?.coverage[r.id] ?? 0) >= 0.0001,
  )

  function change(patch: Partial<RecipeOutput>) {
    if (!recipe) return
    const next = { ...recipe, ...patch }
    if (geometry(next) !== geometry(recipe)) next.logo_reviewed = false
    setPast([...past.slice(-49), recipe])
    setFuture([])
    setLocal(next)
    setError("")
  }
  function edit(patch: Partial<Region>) {
    change({
      regions: regions.map((r) => (r === region ? { ...r, ...patch } : r)),
    })
  }
  function move(by: number) {
    const next = [...regions]
    const i = next.indexOf(region)
    next.splice(i, 1)
    next.splice(i + by, 0, region)
    change({ regions: next })
  }
  function accept(next: DraftResponse) {
    setState(next)
    setLocal(undefined)
    client.setQueryData(["picker", itemId], next)
    client.invalidateQueries({ queryKey: ["item", itemId] })
  }
  async function run(
    label: string,
    action: () => Promise<DraftResponse>,
    reset = false,
  ) {
    setBusy(label)
    setError("")
    try {
      accept(await action())
      if (reset) {
        setPast([])
        setFuture([])
        setActive("")
      }
    } catch (e) {
      const detail = (e as { detail?: string | { msg: string }[] })?.detail
      setError(
        typeof detail === "string"
          ? detail
          : Array.isArray(detail)
            ? detail.map((d) => d.msg).join("; ")
            : `${label} failed. Check your connection and retry.`,
      )
    } finally {
      setBusy("")
    }
  }
  function replace(input: File | string) {
    if (
      draft &&
      !window.confirm(
        "Replace the draft photo and reset all draft regions? The published picker will not change.",
      )
    )
      return
    run(
      "Loading photo",
      () =>
        typeof input === "string"
          ? colourPickersSelectSource({
              ...options,
              body: { revision, image_id: input },
            })
          : colourPickersUploadSource({
              ...options,
              body: { revision, file: input },
            }),
      true,
    )
  }
  async function save() {
    if (!dirty || !recipe) return state
    const saved = await colourPickersUpdateDraft({
      ...options,
      body: { revision, recipe },
    })
    accept(saved)
    return saved
  }
  return (
    <Stack spacing={5}>
      <Text role="status">
        {busy
          ? `${busy}…`
          : dirty
            ? "Unsaved edits"
            : draft
              ? `Draft saved · revision ${revision}`
              : "No draft"}{" "}
        ·{" "}
        {published ? `Published version ${published.version}` : "Not published"}
      </Text>
      {error && (
        <Alert status="error" role="alert">
          {error}
        </Alert>
      )}
      <fieldset
        disabled={!!busy}
        style={{ minWidth: 0, pointerEvents: busy ? "none" : "auto" }}
      >
        <Stack spacing={5}>
          <details open={!draft}>
            <summary>
              {draft ? "Replace draft photograph" : "1. Choose a photograph"}
            </summary>
            <Text my={2}>
              PNG, JPEG or WebP up to 20 MB / 20 MP. A transparent background
              works best. Uploading saves a new draft.
            </Text>
            <Input
              type="file"
              aria-label="Upload photograph"
              accept="image/png,image/jpeg,image/webp"
              onChange={(e) => {
                const file = e.target.files?.[0]
                if (file) replace(file)
                e.target.value = ""
              }}
            />
            {images.data?.data.length ? (
              <Wrap mt={3}>
                <Select
                  maxW="xs"
                  aria-label="Item photograph"
                  value={gallery}
                  onChange={(e) => setGallery(e.target.value)}
                  placeholder="Choose from gallery"
                >
                  {images.data.data.map((im, i) => (
                    <option key={im.id} value={im.id}>
                      {im.name || `Image ${i + 1}`}
                    </option>
                  ))}
                </Select>
                <Button isDisabled={!gallery} onClick={() => replace(gallery)}>
                  Use gallery image
                </Button>
              </Wrap>
            ) : null}
            {images.isError && (
              <Text>Gallery unavailable. Upload a copy instead.</Text>
            )}
          </details>
          {draft && recipe && region && (
            <>
              <Wrap>
                <Button
                  isDisabled={!past.length}
                  onClick={() => {
                    setFuture([...future, recipe])
                    setLocal(past[past.length - 1])
                    setPast(past.slice(0, -1))
                  }}
                >
                  Undo
                </Button>
                <Button
                  isDisabled={!future.length}
                  onClick={() => {
                    setPast([...past, recipe])
                    setLocal(future[future.length - 1])
                    setFuture(future.slice(0, -1))
                  }}
                >
                  Redo
                </Button>
                <Button isDisabled={!dirty} onClick={() => run("Saving", save)}>
                  Save draft
                </Button>
                <Button
                  variant="primary"
                  onClick={() =>
                    run("Generating", async () =>
                      colourPickersGenerate({
                        ...options,
                        body: { revision: (await save()).revision ?? 0 },
                      }),
                    )
                  }
                >
                  Generate preview
                </Button>
              </Wrap>
              <Text>
                {current
                  ? `Current masks · ${(
                      (draft.generated?.unassigned_fraction ?? 0) * 100
                    ).toFixed(1)}% fixed original`
                  : "Generate to refresh the masks. Generation saves your edits."}{" "}
                {draft.source.needs_outline &&
                  "Outline the foreground before generating."}
              </Text>
              <Grid
                templateColumns={{
                  base: "minmax(0,1fr)",
                  md: "minmax(0,1fr) minmax(0,1fr)",
                }}
                gap={6}
              >
                <ColourMaskEditor
                  key={draft.source.asset.id}
                  itemId={itemId}
                  draft={draft}
                  recipe={recipe}
                  region={region}
                  change={change}
                  edit={edit}
                />
                <Stack spacing={4}>
                  <Heading size="md">2. Define regions</Heading>
                  <Wrap>
                    {regions.map((r) => (
                      <Button
                        key={r.id}
                        aria-pressed={r === region}
                        colorScheme={r === region ? "teal" : "gray"}
                        onClick={() => setActive(r.id)}
                      >
                        {r.label || "Unnamed"}{" "}
                        {current &&
                          `${(
                            (draft.generated?.coverage[r.id] ?? 0) * 100
                          ).toFixed(1)}%`}
                      </Button>
                    ))}
                  </Wrap>
                  <Wrap>
                    <Button
                      size="sm"
                      isDisabled={regions.length >= 8}
                      onClick={() => {
                        const id = crypto.randomUUID()
                        change({
                          regions: [
                            ...regions,
                            {
                              id,
                              label: `Region ${regions.length + 1}`,
                              zone: "body",
                            },
                          ],
                        })
                        setActive(id)
                      }}
                    >
                      Add region
                    </Button>
                    <Button
                      size="sm"
                      isDisabled={region === regions[0]}
                      onClick={() => move(-1)}
                    >
                      Earlier
                    </Button>
                    <Button
                      size="sm"
                      isDisabled={region === regions[regions.length - 1]}
                      onClick={() => move(1)}
                    >
                      Later
                    </Button>
                    <Button
                      size="sm"
                      isDisabled={regions.length === 1}
                      onClick={() =>
                        change({
                          regions: regions.filter((r) => r !== region),
                          strokes: recipe.strokes?.filter(
                            (s) => s.target !== region.id,
                          ),
                        })
                      }
                    >
                      Remove region
                    </Button>
                  </Wrap>
                  <label>
                    Region name
                    <Input
                      value={region.label}
                      maxLength={40}
                      onChange={(e) => edit({ label: e.target.value })}
                    />
                  </label>
                  <label>
                    Search area
                    <Select
                      value={region.zone ?? "body"}
                      onChange={(e) =>
                        edit({ zone: e.target.value as Region["zone"] })
                      }
                    >
                      <option value="body">Below rim</option>
                      <option value="top">Above rim</option>
                      <option value="all">Whole foreground</option>
                    </Select>
                  </label>
                  <Checkbox
                    isChecked={!!region.fill_zone}
                    onChange={(e) => edit({ fill_zone: e.target.checked })}
                  >
                    Fill area without sampling
                  </Checkbox>
                  <label>
                    Colour tolerance{" "}
                    <input
                      type="range"
                      disabled={region.fill_zone}
                      min=".01"
                      max="1"
                      step=".01"
                      value={region.tolerance ?? 0.28}
                      onChange={(e) => edit({ tolerance: +e.target.value })}
                    />{" "}
                    {region.tolerance ?? 0.28}
                  </label>
                  <label>
                    Surface shading{" "}
                    <input
                      type="range"
                      min="0"
                      max="1"
                      step=".01"
                      value={recipe.shading ?? 0.7}
                      onChange={(e) => change({ shading: +e.target.value })}
                    />{" "}
                    {recipe.shading ?? 0.7}
                  </label>
                  <Heading size="md">3. Palette · {region.label}</Heading>
                  {palette.isError ? (
                    <Button onClick={() => palette.refetch()}>
                      Retry loading colours
                    </Button>
                  ) : !palette.data?.length ? (
                    <Text>
                      {palette.isPending
                        ? "Loading colours…"
                        : "Approve filaments with hex colours in the filament editor first."}
                    </Text>
                  ) : (
                    <>
                      <Checkbox
                        isChecked={region.palette_mode !== "selected"}
                        onChange={(e) =>
                          edit({
                            palette_mode: e.target.checked
                              ? "all_approved"
                              : "selected",
                          })
                        }
                      >
                        All approved colours
                      </Checkbox>
                      {region.palette_mode === "selected" && (
                        <Stack maxH="190px" overflowY="auto">
                          {palette.data.map((c) => (
                            <Checkbox
                              key={c.id}
                              isChecked={
                                region.filament_ids?.includes(c.id) ?? false
                              }
                              onChange={(e) => {
                                const ids = choices(region).map((v) => v.id)
                                edit({
                                  filament_ids: e.target.checked
                                    ? [...ids, c.id]
                                    : ids.filter((id) => id !== c.id),
                                  ...(!e.target.checked &&
                                  region.default_filament_id === c.id
                                    ? { default_filament_id: null }
                                    : {}),
                                })
                              }}
                            >
                              {c.colour} · {c.manufacturer} {c.material}
                            </Checkbox>
                          ))}
                        </Stack>
                      )}
                      <label>
                        Default colour
                        <Select
                          placeholder="Choose a default"
                          value={region.default_filament_id ?? ""}
                          onChange={(e) =>
                            edit({
                              default_filament_id: e.target.value || null,
                            })
                          }
                        >
                          {choices(region).map((c) => (
                            <option key={c.id} value={c.id}>
                              {c.colour} · {c.manufacturer} {c.material}
                            </option>
                          ))}
                        </Select>
                      </label>
                    </>
                  )}
                </Stack>
              </Grid>
              {preview && (
                <Box borderTopWidth="1px" pt={6}>
                  <StoolColourPicker
                    key={draft.generated?.fingerprint}
                    config={preview}
                    onReady={setReady}
                  />
                </Box>
              )}
              <Text>
                Publishing requires current, non-empty masks, a default for each
                region and confirmation of the fixed details. Preview selections
                do not change defaults.
              </Text>
              <Wrap>
                <Button
                  variant="primary"
                  isDisabled={
                    !preview || !ready || !valid || !recipe.logo_reviewed
                  }
                  onClick={() => {
                    if (
                      window.confirm(
                        "Publish this preview and its defaults to customers?",
                      )
                    )
                      run("Publishing", async () =>
                        colourPickersPublish({
                          ...options,
                          body: { revision: (await save()).revision ?? 0 },
                        }),
                      )
                  }}
                >
                  Publish picker
                </Button>
                {published && (
                  <Button
                    isDisabled={dirty}
                    onClick={() => {
                      if (
                        window.confirm(
                          "Hide the picker from customers and keep this draft?",
                        )
                      )
                        run("Unpublishing", () =>
                          colourPickersUnpublish({
                            ...options,
                            body: { revision },
                          }),
                        )
                    }}
                  >
                    Unpublish
                  </Button>
                )}
                <Button
                  colorScheme="red"
                  variant="outline"
                  onClick={() => {
                    if (
                      window.confirm(
                        "Permanently remove this draft, published picker and all picker images?",
                      )
                    )
                      run(
                        "Removing",
                        async () => {
                          await colourPickersRemove({
                            ...options,
                            query: { revision },
                          })
                          return { revision: 0 }
                        },
                        true,
                      )
                  }}
                >
                  Remove picker
                </Button>
              </Wrap>
            </>
          )}
        </Stack>
      </fieldset>
    </Stack>
  )
}
