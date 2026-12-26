import { RepeatIcon } from "@chakra-ui/icons"
import {
  Button,
  Menu,
  MenuButton,
  MenuItem,
  MenuList,
} from "@chakra-ui/react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"

import { filamentsImportBambuEu } from "../../client/sdk.gen"
import type { FilamentImportRequest } from "../../client/types.gen"
import useCustomToast from "../../hooks/useCustomToast"
import { handleError } from "../../utils"

type Product = NonNullable<FilamentImportRequest["product"]>

const PRODUCTS: [Product, string][] = [
  ["petg-basic", "PETG Basic"],
  ["pla-basic", "PLA Basic"],
  ["pla-matte", "PLA Matte"],
  ["pla-translucent", "PLA Translucent"],
  ["tpu-95a-hf", "TPU 95A HF"],
]

export default function ImportFilamentsButton() {
  const queryClient = useQueryClient()
  const showToast = useCustomToast()
  const [pendingProduct, setPendingProduct] = useState<Product | null>(null)
  const mutation = useMutation({
    mutationFn: (product: Product) =>
      filamentsImportBambuEu({ body: { product }, throwOnError: true }),
    onSuccess: async (result) => {
      await queryClient.invalidateQueries({ queryKey: ["filaments"] })
      showToast(
        "EU stock refreshed",
        `${
          result.imported
        } ${result.product_name ?? ""} colours saved. UBDM stock counts preserved. ${
          result.hex_error ??
          `${result.hex_updated ?? 0} hex codes updated from Bambu.`
        }`,
        result.hex_error ? "error" : "success",
      )
    },
    onError: (error: unknown) => handleError(error, showToast),
    onSettled: () => setPendingProduct(null),
  })

  return (
    <Menu>
      <MenuButton
        as={Button}
        leftIcon={<RepeatIcon />}
        isLoading={mutation.isPending}
        loadingText={
          pendingProduct
            ? `Checking ${
                PRODUCTS.find(([key]) => key === pendingProduct)?.[1]
              }`
            : "Checking EU stock"
        }
      >
        Import / refresh Bambu EU
      </MenuButton>
      <MenuList>
        {PRODUCTS.map(([key, label]) => (
          <MenuItem
            key={key}
            onClick={() => {
              setPendingProduct(key)
              mutation.mutate(key)
            }}
            isDisabled={mutation.isPending}
          >
            {label}
          </MenuItem>
        ))}
      </MenuList>
    </Menu>
  )
}
