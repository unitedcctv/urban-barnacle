import { type Page, expect, test } from "@playwright/test"
import type { StoolColourPublic } from "../src/client"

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

async function mockProduct(page: Page, id = itemId) {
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
        can_edit: false,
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
      name: "Splash stool: Top Ocean Blue, Body Cream, Pattern Coral",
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
        name: "Splash stool: Top Cream, Body Cream, Pattern Ocean Blue",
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

test("empty and failed palettes do not offer a custom-colour enquiry", async ({
  page,
}) => {
  await mockProduct(page)
  await page.route("**/api/v1/filaments/palette", (route) =>
    route.fulfill({ json: [] }),
  )
  await page.goto(`/item?id=${itemId}`)
  await expect(
    page.getByText(/Colour customisation is currently unavailable/),
  ).toBeVisible()
  await expect(
    page.getByRole("button", { name: "Enquire about these colours" }),
  ).toBeDisabled()
  await page.route("**/api/v1/filaments/palette", (route) =>
    route.fulfill({ status: 503, json: { detail: "Unavailable" } }),
  )
  await page.reload()
  await expect(
    page.getByText("We couldn't load the available colours."),
  ).toBeVisible({ timeout: 15000 })
  await expect(
    page.getByRole("button", { name: "Enquire about these colours" }),
  ).toBeDisabled()
  await page.route("**/api/v1/filaments/palette", (route) =>
    route.fulfill({ json: palette }),
  )
  await page.getByRole("button", { name: "Try again", exact: true }).click()
  await expect(
    page.getByRole("button", { name: "Enquire about these colours" }),
  ).toBeEnabled()
})

test("missing preview assets show the original photo with clear feedback", async ({
  page,
}) => {
  await mockProduct(page)
  await page.route("**/assets/stools/splash/body.png", (route) => route.abort())
  await page.goto(`/item?id=${itemId}`)
  await expect(page.getByText(/The colour preview couldn't load/)).toBeVisible()
  await expect(
    page.getByRole("img", { name: "Splash stool in its original colours" }),
  ).toBeVisible()
  await expect(
    page.getByRole("button", { name: "Enquire about these colours" }),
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
