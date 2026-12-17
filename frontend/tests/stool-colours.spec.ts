import { type Page, expect, test } from "@playwright/test"
import type { DraftResponse, StoolColourPublic } from "../src/client"

test.use({ storageState: { cookies: [], origins: [] } })

const itemId = "00000000-0000-4000-8000-000000000010"
const palette: StoolColourPublic[] = [
  { colour: "Ocean Blue", colour_hex: "#275d92" },
  { colour: "Cream", colour_hex: "#eee2bf" },
  { colour: "Coral", colour_hex: "#e56c53" },
].map((colour, index) => ({
  ...colour,
  id: `00000000-0000-4000-8000-00000000000${index + 1}`,
  manufacturer: "Example",
  material: "PETG",
}))

const photo = "/assets/stools/splash"
const config = {
  version: 4,
  width: 380,
  height: 684,
  original_url: `${photo}/original.png`,
  shadows_url: `${photo}/shadows.png`,
  highlights_url: `${photo}/highlights.png`,
  fixed_url: `${photo}/details.png`,
  regions: ["Top", "Body", "Pattern"].map((label, i) => ({
    label,
    id: label.toLowerCase(),
    mask_url: `${photo}/${label.toLowerCase()}.png`,
    palette,
    default_filament_id: palette[i].id,
  })),
}
async function mockProduct(
  page: Page,
  id = itemId,
  picker: typeof config | null = id === itemId ? config : null,
  editor = false,
) {
  await page.route("**/api/v1/navigation/", (route) =>
    route.fulfill({ json: [] }),
  )
  await page.route(`**/api/v1/items/${id}`, (route) =>
    route.fulfill({
      json: {
        item: {
          id,
          title: "Splash stool",
          owner_id: "00000000-0000-4000-8000-000000000099",
          image_urls: ["/assets/stools/splash/original.png"],
          price: 125,
          is_sold: false,
        },
        can_edit: editor,
        colour_picker: picker,
      },
    }),
  )
  await page.route("**/api/v1/filaments/palette", (route) =>
    route.fulfill({ json: palette }),
  )
}

for (const width of [375, 1280]) {
  test(`selects independent colours and sends their references in an enquiry at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 })
    await mockProduct(page)
    let submitted = false
    await page.route("**/api/v1/enquiries/", async (route) => {
      const body = route.request().postDataJSON()
      expect(body.subject).toBe("Splash stool")
      expect(body.message).toContain(`Product reference: ${itemId}`)
      expect(body.message).toContain("Top: Cream")
      expect(body.message).toContain("Body: Cream")
      expect(body.message).toContain("Pattern: Ocean Blue")
      expect(body.message).toContain(palette[0].id)
      expect(body.message).toContain(palette[1].id)
      expect(body.message).toContain("Could you make two?")
      submitted = true
      await route.fulfill({ json: { message: "Thank you for your enquiry." } })
    })
    await page.goto(`/item?id=${itemId}`)
    const preview = page.getByRole("img", {
      name: "Colour preview: Top Ocean Blue, Body Cream, Pattern Coral",
    })
    await expect(preview).toBeVisible()
    const top = page.getByRole("radiogroup", { name: "Top colour" })
    const body = page.getByRole("radiogroup", { name: "Body colour" })
    const pattern = page.getByRole("radiogroup", { name: "Pattern colour" })
    await top.getByText("Cream", { exact: true }).click()
    await expect(body.getByRole("radio", { name: /Cream/ })).toBeChecked()
    await expect(pattern.getByRole("radio", { name: /Coral/ })).toBeChecked()
    await pattern.getByText("Ocean Blue", { exact: true }).click()
    await expect(
      page.getByRole("img", {
        name: "Colour preview: Top Cream, Body Cream, Pattern Ocean Blue",
      }),
    ).toBeVisible()
    await page.getByRole("button", { name: "Reset colours" }).click()
    await expect(preview).toBeVisible()
    // Keyboard selection must update the same preview and enquiry state.
    await top.getByRole("radio", { name: /Ocean Blue/ }).focus()
    await page.keyboard.press("ArrowRight")
    await expect(top.getByRole("radio", { name: /Cream/ })).toBeChecked()
    await pattern.getByText("Ocean Blue", { exact: true }).click()
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true)
    await expect(
      page.getByRole("button", { name: "Buy original piece - €125.00" }),
    ).toBeVisible()
    await page
      .getByRole("button", { name: "Enquire about these colours" })
      .click()
    expect(submitted).toBe(false)
    await expect(page.getByRole("textbox", { name: "Message" })).toHaveValue(
      /Pattern: Ocean Blue/,
    )
    await page
      .getByRole("textbox", { name: "Name", exact: true })
      .fill("Stool customer")
    await page
      .getByRole("textbox", { name: "Email", exact: true })
      .fill("customer@example.com")
    const message = page.getByRole("textbox", { name: "Message" })
    await message.fill(`${await message.inputValue()}\nCould you make two?`)
    await page
      .getByRole("button", { name: "Send message", exact: true })
      .click()
    await expect(page.getByText("Message sent.", { exact: true })).toBeVisible()
    expect(submitted).toBe(true)
  })
}

test("ordinary products keep the original enquiry and never load the palette", async ({
  page,
}) => {
  const otherId = "00000000-0000-4000-8000-000000000011"
  await mockProduct(page, otherId)
  let requestedPalette = false
  page.on("request", (request) => {
    if (request.url().includes("/filaments/palette")) requestedPalette = true
  })
  await page.goto(`/item?id=${otherId}`)
  await expect(
    page.getByRole("heading", { name: "Splash stool" }),
  ).toBeVisible()
  await expect(
    page.getByRole("region", { name: "Choose your stool colours" }),
  ).toHaveCount(0)
  await page.getByRole("button", { name: "Enquiries", exact: true }).click()
  await expect(page.getByLabel("Subject (optional)")).toHaveValue(
    "Splash stool",
  )
  await expect(page.getByRole("textbox", { name: "Message" })).toBeEmpty()
  expect(requestedPalette).toBe(false)
})

test("a region without approved choices blocks custom enquiries", async ({
  page,
}) => {
  await mockProduct(page, itemId, {
    ...config,
    regions: [config.regions[0], { ...config.regions[1], palette: [] }],
  })
  await page.goto(`/item?id=${itemId}`)
  await expect(
    page.getByText(/Colour customisation is currently unavailable/),
  ).toBeVisible()
  await expect(
    page.getByRole("button", { name: "Enquire about these colours" }),
  ).toBeDisabled()
})

test("missing preview assets show the original photo with clear feedback", async ({
  page,
}) => {
  await mockProduct(page)
  await page.route("**/assets/stools/splash/body.png", (route) => route.abort())
  await page.goto(`/item?id=${itemId}`)
  await expect(page.getByText(/The colour preview couldn't load/)).toBeVisible()
  await expect(
    page.getByRole("img", { name: "Stool in its original colours" }),
  ).toBeVisible()
  await expect(
    page.getByRole("button", { name: "Enquire about these colours" }),
  ).toBeDisabled()
})

test("editor saves corrections, resumes, generates and explicitly publishes", async ({
  page,
}) => {
  await mockProduct(page, itemId, null, true)
  await page.route("**/api/v1/images/**", (r) =>
    r.fulfill({ json: { data: [], count: 0 } }),
  )
  let state: DraftResponse = { revision: 0 }
  const asset = (name: string) => ({
    id: name,
    key: name,
    url: `${photo}/${name}.png`,
  })
  await page.route("**/colour-picker/**", async (r) => {
    const req = r.request()
    const action = req.url().split("/").pop()
    if (req.url().includes("/assets/"))
      return r.fulfill({
        path: `public${photo}/${action}.png`,
        contentType: "image/png",
      })
    if (action === "source") {
      expect(req.headers()["content-type"]).toContain("multipart/form-data")
      state = {
        revision: 1,
        draft: {
          source: {
            asset: asset("original"),
            width: 380,
            height: 684,
            needs_outline: false,
          },
          recipe: {
            regions: config.regions.map(
              ({ id, label, default_filament_id }) => ({
                id,
                label,
                default_filament_id,
              }),
            ),
          },
        },
      }
    } else if (req.method() !== "GET") {
      const body = req.postDataJSON()
      expect(body.revision).toBe(state.revision)
      state.revision = body.revision + 1
      if (action === "draft" && state.draft) state.draft.recipe = body.recipe
      if (action === "generate" && state.draft) {
        state.generated_is_current = true
        state.draft.generated = {
          fingerprint: "test",
          masks: {
            top: asset("top"),
            body: asset("body"),
            pattern: asset("pattern"),
          },
          fixed: asset("details"),
          highlights: asset("highlights"),
          shadows: asset("shadows"),
          coverage: { top: 0.2, body: 0.4, pattern: 0.4 },
          unassigned_fraction: 0,
        }
      }
      if (action === "publish") state.published = config
    }
    return r.fulfill({ json: state })
  })
  await page.goto(`/item?id=${itemId}`)
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true })
  await button("Edit Item").click()
  await button("Add colour picker").click()
  await page
    .getByLabel("Upload photograph")
    .setInputFiles(`public${photo}/original.png`)
  await page.getByLabel("Region name").fill("Seat")
  await page.setViewportSize({ width: 375, height: 820 })
  await page
    .getByRole("img", { name: "Mask editing photo" })
    .click({ position: { x: 150, y: 45 } })
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true)
  await page.getByLabel("Editing tool").selectOption({ label: "Paint region" })
  await page.getByRole("img", { name: "Mask editing photo" }).click()
  await button("Undo").click()
  await button("Redo").click()
  await button("Save draft").click()
  await expect(page.getByText(/Draft saved · revision 2/)).toBeVisible()
  expect(state.draft?.recipe.strokes).toHaveLength(1)
  expect(state.draft?.recipe.regions[0].samples).toHaveLength(1)
  await page.reload()
  await expect(page.getByLabel("Region name")).toHaveValue("Seat")
  await button("Generate preview").click()
  await expect(
    page.getByRole("img", { name: /Colour preview: Seat/ }),
  ).toBeVisible()
  expect(state.published).toBeFalsy()
  await page.getByText("I checked the logo and fixed details").click()
  page.once("dialog", (d) => d.accept())
  await button("Publish picker").click()
  await expect(page.getByText(/Published version 4/)).toBeVisible()
})

test("eight region enquiry survives refresh and reports missing storage", async ({
  page,
}) => {
  const regions = Array.from({ length: 8 }, (_, i) => ({
    ...config.regions[i % 3],
    id: `r${i}`,
    label: `Part ${i + 1}`,
    palette: [palette[0]],
    default_filament_id: palette[0].id,
  }))
  await mockProduct(page, itemId, { ...config, regions })
  await page.goto(`/item?id=${itemId}`)
  await page
    .getByRole("button", { name: "Enquire about these colours" })
    .click()
  await expect(page).toHaveURL(/draft=/)
  expect(page.url()).not.toContain("Ocean")
  await page.reload()
  await expect(page.getByRole("textbox", { name: "Message" })).toHaveValue(
    /design version: 4[\s\S]+Part 8: Ocean Blue/,
  )
  await page.evaluate(() => sessionStorage.clear())
  await page.reload()
  await expect(page.getByText(/unavailable or have expired/)).toBeVisible()
  await expect(
    page.getByRole("button", { name: "Send message" }),
  ).toBeDisabled()
})

test("same-page contact navigation protects an edited enquiry draft", async ({
  page,
}) => {
  await mockProduct(page)
  await page.goto("/contact?subject=Splash%20stool&message=Top%3A%20Cream")
  await page.getByRole("textbox", { name: "Message" }).fill("My custom draft")
  await page
    .getByRole("textbox", { name: "Name", exact: true })
    .fill("Customer")
  await page.getByRole("link", { name: "Contact", exact: true }).last().click()
  await expect(page.getByText(/You opened another enquiry/)).toBeVisible()
  await expect(page.getByRole("textbox", { name: "Message" })).toHaveValue(
    "My custom draft",
  )
  await page.getByRole("button", { name: "Use new details" }).click()
  await expect(page.getByRole("textbox", { name: "Message" })).toBeEmpty()
  await expect(page.getByLabel("Subject (optional)")).toBeEmpty()
  await expect(
    page.getByRole("textbox", { name: "Name", exact: true }),
  ).toHaveValue("Customer")
})
