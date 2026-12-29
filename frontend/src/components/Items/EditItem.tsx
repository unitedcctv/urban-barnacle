import {
  AddIcon,
  CloseIcon,
  ViewIcon,
  ViewOffIcon,
} from "@chakra-ui/icons"
import {
  Box,
  Button,
  Checkbox,
  CheckboxGroup,
  FormControl,
  FormErrorMessage,
  FormLabel,
  HStack,
  IconButton,
  Input,
  Textarea,
  VStack,
  Wrap,
  WrapItem,
} from "@chakra-ui/react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"
import { useEffect, useRef, useState } from "react"
import { type SubmitHandler, useForm } from "react-hook-form"
import type { ItemPublic } from "../../client"
import type { UserPublic } from "../../client"
import {
  imagesGetItemImages,
  itemsUpdateItem,
} from "../../client/sdk.gen"
import type { ItemSubheading, ItemUpdate } from "../../client/types.gen"
import {
  FILAMENT_PRODUCTS,
  type FilamentProduct,
  PRODUCT_LABELS,
} from "../../filamentProducts"
import useCustomToast from "../../hooks/useCustomToast"
import { handleError } from "../../utils"

import ImagesUploader from "../Common/ImagesUploader"

// Normalise stored subheadings (older rows may hold plain strings)
const toSubheadings = (list: unknown): ItemSubheading[] =>
  Array.isArray(list)
    ? list.map((s) =>
        typeof s === "string"
          ? { text: s, show_on_card: false }
          : (s as ItemSubheading),
      )
    : []

const sortedProducts = (list: FilamentProduct[]) =>
  [...list].sort((a, b) => a.localeCompare(b))

const EditItem = ({
  item,
  onSuccess,
  onDelete,
  buttonsDisabled,
}: {
  item: ItemPublic
  onSuccess: () => void
  onDelete?: () => Promise<void>
  buttonsDisabled?: boolean
}) => {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const currentUser = queryClient.getQueryData<UserPublic>(["currentUser"])
  const showToast = useCustomToast()

  // Fetch existing images with proper IDs for deletion
  const { data: existingImages = [] } = useQuery({
    queryKey: ["itemImages", item.id],
    queryFn: async () => {
      const response = await imagesGetItemImages({
        path: { item_id: item.id },
        throwOnError: true,
      })
      return response.data.map((img) => ({
        id: img.id,
        name: img.name,
        url: img.path,
      }))
    },
    enabled: !!item.id,
  })

  // Store original values for comparison
  // Convert image_urls array to comma-separated string for backward compatibility
  const imagesString = item?.image_urls?.join(",") || ""
  const originalSubheadings = toSubheadings(item?.subheadings)
  const originalProducts = item?.products ?? []
  const originalValues = {
    title: item?.title || "",
    description: item?.description || "",
    price: item?.price ?? 0,
    images: imagesString,
    subheadings: originalSubheadings,
    products: originalProducts,
  }

  const [originalImages, setOriginalImages] = useState<string>("")
  const [currentImages, setCurrentImages] = useState<string>("")
  const [imagesDeleted, setImagesDeleted] = useState(false)
  const [subheadings, setSubheadings] =
    useState<ItemSubheading[]>(originalSubheadings)
  const [products, setProducts] =
    useState<FilamentProduct[]>(originalProducts)
  const [hasChanges, setHasChanges] = useState(false)

  const {
    register,
    handleSubmit,
    reset,
    setValue,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<ItemPublic>({

    mode: "onBlur",
    criteriaMode: "all",
    defaultValues: {
      id: item?.id,
      owner_id: item?.owner_id || currentUser?.id,
      title: item?.title,
      description: item?.description || "",
      subheadings: originalSubheadings,
      products: originalProducts,
      price: item?.price ?? 0,
      images: imagesString,
    },
  })

  // Auto-grow textarea helpers for the description field
  const descriptionField = register("description")
  const descriptionEl = useRef<HTMLTextAreaElement | null>(null)
  const autosizeTextarea = (el: HTMLTextAreaElement | null) => {
    if (!el) return
    el.style.height = "auto"
    el.style.height = `${el.scrollHeight}px`
  }

  // Watch form values for changes
  const watchedValues = watch()

  // Keep the textarea sized to its content (also after form reset)
  useEffect(() => {
    autosizeTextarea(descriptionEl.current)
  }, [watchedValues.description])

  // Initialize images and subheadings state
  useEffect(() => {
    setOriginalImages(imagesString)
    setCurrentImages(imagesString)
    setImagesDeleted(false)
    setSubheadings(toSubheadings(item?.subheadings))
    setProducts(item?.products ?? [])
  }, [imagesString, item?.subheadings, item?.products])

  // Check for changes whenever form values or images change
  useEffect(() => {
    const formHasChanges =
      (watchedValues.title || "") !== originalValues.title ||
      (watchedValues.description || "") !== originalValues.description ||
      Number(watchedValues.price ?? 0) !== originalValues.price ||
      currentImages !== originalImages ||
      imagesDeleted ||
      JSON.stringify(subheadings) !== JSON.stringify(originalSubheadings) ||
      JSON.stringify(sortedProducts(products)) !==
        JSON.stringify(sortedProducts(originalProducts))

    setHasChanges(formHasChanges)
  }, [
    watchedValues,
    currentImages,
    originalImages,
    imagesDeleted,
    subheadings,
    originalSubheadings,
    products,
    originalProducts,
    originalValues,
  ])

  const mutation = useMutation({
    mutationFn: (data: ItemUpdate) =>
      itemsUpdateItem({
        path: { id: item.id },
        body: { ...data, title: data.title ?? "" },
        throwOnError: true,
      }),
    onSuccess: () => {
      showToast("Success!", "Item updated successfully.", "success")
      reset()
      queryClient.invalidateQueries({ queryKey: ["items"] }) // Ensure item list refreshes
      queryClient.invalidateQueries({ queryKey: ["itemImages", item.id] }) // Refresh images
      onSuccess()
    },
    onError: (err: unknown) => {
      handleError(err, showToast)
    },
  })

  const handleImagesChange = (urls: string) => {
    setCurrentImages(urls)
    setValue("images", urls, { shouldDirty: true })
    // Track if images were deleted
    if (urls !== originalImages) {
      setImagesDeleted(originalImages !== "" && urls === "")
    }
  }

  const updateSubheadings = (next: ItemSubheading[]) => {
    setSubheadings(next)
    setValue("subheadings", next, { shouldDirty: true })
  }

  const addSubheading = () =>
    updateSubheadings([...subheadings, { text: "", show_on_card: false }])

  const removeSubheading = (index: number) =>
    updateSubheadings(subheadings.filter((_, i) => i !== index))

  const changeSubheading = (index: number, value: string) =>
    updateSubheadings(
      subheadings.map((heading, i) =>
        i === index ? { ...heading, text: value } : heading,
      ),
    )

  const toggleSubheadingOnCard = (index: number) =>
    updateSubheadings(
      subheadings.map((heading, i) =>
        i === index
          ? { ...heading, show_on_card: !heading.show_on_card }
          : heading,
      ),
    )

  const updateProducts = (next: (string | number)[]) => {
    const nextProducts = next as FilamentProduct[]
    setProducts(nextProducts)
    setValue("products", nextProducts, { shouldDirty: true })
  }

  const onSubmit: SubmitHandler<ItemUpdate> = (data) => {
    const updatedData = {
      ...data,
      title: data.title ?? "",
    }
    mutation.mutate(updatedData)
  }

  return (
    <Box as="form" onSubmit={handleSubmit(onSubmit)}>
      {/* Title Field */}
      <FormControl isRequired isInvalid={!!errors.title}>
        <FormLabel htmlFor="title">Title</FormLabel>
        <Input
          id="title"
          {...register("title", {
            required: "Title is required.",
          })}
          placeholder="Title"
          type="text"
        />
        {errors.title && (
          <FormErrorMessage>{errors.title.message}</FormErrorMessage>
        )}
      </FormControl>

      <FormControl mt={4}>
        <FormLabel>Sub headings</FormLabel>
        <VStack align="stretch" spacing={2}>
          {subheadings.map((heading, index) => (
            <HStack key={index} spacing={2}>
              <Input
                value={heading.text}
                placeholder="Sub heading"
                onChange={(e) => changeSubheading(index, e.target.value)}
              />
              <IconButton
                aria-label={
                  heading.show_on_card
                    ? "Hide on item card"
                    : "Show on item card"
                }
                title={
                  heading.show_on_card
                    ? "Shown on item card"
                    : "Hidden on item card"
                }
                icon={heading.show_on_card ? <ViewIcon /> : <ViewOffIcon />}
                size="sm"
                variant="ghost"
                colorScheme={heading.show_on_card ? "blue" : undefined}
                onClick={() => toggleSubheadingOnCard(index)}
              />
              <IconButton
                aria-label="Remove sub heading"
                icon={<CloseIcon />}
                size="sm"
                variant="ghost"
                onClick={() => removeSubheading(index)}
              />
            </HStack>
          ))}
        </VStack>
        <Button
          mt={2}
          size="sm"
          variant="outline"
          leftIcon={<AddIcon />}
          onClick={addSubheading}
          type="button"
        >
          Add sub heading
        </Button>
      </FormControl>

      <FormControl mt={4}>
        <FormLabel>Filament products</FormLabel>
        <CheckboxGroup value={products} onChange={updateProducts}>
          <Wrap spacing={4}>
            {FILAMENT_PRODUCTS.map((product) => (
              <WrapItem key={product}>
                <Checkbox value={product}>{PRODUCT_LABELS[product]}</Checkbox>
              </WrapItem>
            ))}
          </Wrap>
        </CheckboxGroup>
      </FormControl>

      <FormControl mt={4}>
        <FormLabel htmlFor="description">Description</FormLabel>
        <Textarea
          id="description"
          {...descriptionField}
          placeholder="Description"
          rows={3}
          resize="none"
          overflow="hidden"
          ref={(el) => {
            descriptionField.ref(el)
            descriptionEl.current = el
            autosizeTextarea(el)
          }}
          onInput={(e) => autosizeTextarea(e.currentTarget)}
        />
      </FormControl>

      <FormControl mt={4} isInvalid={!!errors.price}>
        <FormLabel htmlFor="price">Price (€)</FormLabel>
        <Input
          id="price"
          {...register("price", {
            valueAsNumber: true,
            min: { value: 0, message: "Price cannot be negative" },
          })}
          placeholder="0.00"
          type="number"
          step="0.01"
          min="0"
        />
        {errors.price && (
          <FormErrorMessage>{errors.price.message}</FormErrorMessage>
        )}
      </FormControl>

      <FormControl mt={4}>
        <FormLabel>Images</FormLabel>
        <ImagesUploader
          itemId={item?.id}
          existingImages={existingImages}
          onImagesChange={handleImagesChange}
        />
      </FormControl>
      <HStack spacing={4} mt={4}>
        <Button
          variant="primary"
          type="submit"
          isLoading={isSubmitting}
          isDisabled={!hasChanges || buttonsDisabled}
        >
          Update Item
        </Button>
        {item?.id && (
          <Button
            variant="outline"
            onClick={() =>
              navigate({
                to: "/item-colour-zones",
                search: { id: item.id },
              })
            }
          >
            Colour zones
          </Button>
        )}
        {onDelete && (
          <Button
            colorScheme="red"
            onClick={onDelete}
            isDisabled={buttonsDisabled}
          >
            Delete Item
          </Button>
        )}
      </HStack>
    </Box>
  )
}

export default EditItem
