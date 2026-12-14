import {
  Box,
  Button,
  FormControl,
  FormErrorMessage,
  FormLabel,
  HStack,
  Input,
  Modal,
  ModalBody,
  ModalCloseButton,
  ModalContent,
  ModalHeader,
  ModalOverlay,
} from "@chakra-ui/react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useRef, useState } from "react"
import { type SubmitHandler, useForm } from "react-hook-form"
import type { UserPublic } from "../../client"
import { itemsCreateItem, itemsUpdateItem } from "../../client/sdk.gen"
import {
  imagesDeleteItemImages,
  itemsDeleteItem,
} from "../../client/sdk.gen"
import type { ItemCreate } from "../../client/types.gen"
import ImagesUploader, {
  type ImagesUploaderRef,
} from "../../components/Common/ImagesUploader"
import useCustomToast from "../../hooks/useCustomToast"
import { handleError } from "../../utils"

interface CreateItemModalProps {
  isOpen: boolean
  onClose: () => void
}

function CreateItemModal({ isOpen, onClose }: CreateItemModalProps) {
  const [isItemStarted, setIsItemStarted] = useState(false)
  const [createdItemId, setCreatedItemId] = useState<string>("")
  const queryClient = useQueryClient()
  const showToast = useCustomToast()
  const currentUser = queryClient.getQueryData<UserPublic>(["currentUser"])
  const imagesUploaderRef = useRef<ImagesUploaderRef>(null)

  const item: any = {
    id: createdItemId || "",
    owner_id: currentUser?.id || "",
    title: "",
    description: "",
    certificate: "",
    price: 0,
    images: "",
  }

  const {
    register,
    handleSubmit,
    reset,
    setValue,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<any>({
    mode: "onBlur",
    criteriaMode: "all",
    defaultValues: item,
  })

  const createMutation = useMutation({
    mutationFn: (data: ItemCreate) =>
      itemsCreateItem({ body: data, throwOnError: true }),
    onError: (err: unknown) => {
      handleError(err, showToast)
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["items"] })
    },
  })

  const updateMutation = useMutation({
    mutationFn: (data: { itemId: string; body: ItemCreate }) =>
      itemsUpdateItem({
        path: { id: data.itemId },
        body: data.body,
        throwOnError: true,
      }),
    onError: (err: unknown) => {
      handleError(err, showToast)
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["items"] })
    },
  })

  const handleImagesChange = (urls: string) => {
    setValue("images", urls, { shouldDirty: true })
  }

  const handleCancel = async () => {
    // Delete the initialized item and its files if item was created
    if (createdItemId) {
      try {
        // Delete uploaded files first
        await imagesDeleteItemImages({
          path: { item_id: createdItemId },
          throwOnError: true,
        })

        // Delete the item record from database
        await itemsDeleteItem({
          path: { id: createdItemId },
          throwOnError: true,
        })

        showToast("Success", "Item and all associated files deleted", "success")
      } catch (error) {
        console.error("Error deleting item during cancel:", error)
        showToast("Warning", "Some cleanup operations may have failed", "error")
      }
    }

    // Reset all form data
    reset()
    setIsItemStarted(false)
    setCreatedItemId("")
    imagesUploaderRef.current?.reset()

    // Close the modal
    onClose()
  }

  const handleModalClose = async () => {
    // If an item is being edited, clean up
    if (createdItemId) {
      await handleCancel()
    } else {
      reset()
      setIsItemStarted(false)
      onClose()
    }
  }

  const onSubmit: SubmitHandler<any> = async (formData) => {
    if (!isItemStarted) {
      createMutation.mutate(formData, {
        onSuccess: (newItem) => {
          setCreatedItemId(newItem.id)
          showToast("Success!", "Item created successfully.", "success")
          setIsItemStarted(true)
        },
      })
    } else {
      if (!createdItemId) {
        showToast(
          "Error",
          "Cannot update an item without a valid item ID",
          "error",
        )
        return
      }

      updateMutation.mutate(
        { itemId: createdItemId, body: formData },
        {
          onSuccess: () => {
            showToast("Success!", "Item updated successfully.", "success")
            reset()
            setIsItemStarted(false)
            setCreatedItemId("")
            imagesUploaderRef.current?.reset()
            onClose()
          },
        },
      )
    }
  }

  const title = watch("title")

  return (
    <Modal isOpen={isOpen} onClose={handleModalClose} size="2xl">
      <ModalOverlay />
      <ModalContent>
        <ModalHeader>Create New Item</ModalHeader>
        <ModalCloseButton />
        <ModalBody pb={6}>
          <Box as="form" onSubmit={handleSubmit(onSubmit)}>
            {/* Title Field */}
            <FormControl isRequired isInvalid={!!errors.title}>
              <FormLabel htmlFor="title">Title</FormLabel>
              <Input
                id="title"
                {...register("title", { required: "Title is required." })}
                placeholder="Title"
                type="text"
              />
              {errors.title && (
                <FormErrorMessage>
                  {errors.title.message as string}
                </FormErrorMessage>
              )}
            </FormControl>

            {/* Description Field */}
            <FormControl mt={4} isDisabled={!isItemStarted}>
              <FormLabel htmlFor="description">Description</FormLabel>
              <Input
                id="description"
                {...register("description")}
                placeholder="Description"
              />
            </FormControl>

            {/* Price Field */}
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
                <FormErrorMessage>
                  {errors.price.message as string}
                </FormErrorMessage>
              )}
            </FormControl>

            {/* Images Uploader */}
            <FormControl mt={4} isDisabled={!isItemStarted}>
              <FormLabel>Images</FormLabel>
              <Box
                opacity={!isItemStarted ? 0.6 : 1}
                pointerEvents={!isItemStarted ? "none" : "auto"}
              >
                <ImagesUploader
                  ref={imagesUploaderRef}
                  itemId={createdItemId}
                  onImagesChange={handleImagesChange}
                />
              </Box>
            </FormControl>

            {/* Action Buttons */}
            <HStack spacing={4} mt={6}>
              <Button
                variant="primary"
                type="submit"
                isLoading={isSubmitting}
                isDisabled={!isItemStarted && !title}
                flex={1}
              >
                {isItemStarted ? "Update Item" : "Initialize Item"}
              </Button>
              <Button
                variant="outline"
                onClick={handleCancel}
                isDisabled={isSubmitting}
                flex={1}
              >
                Cancel
              </Button>
            </HStack>
          </Box>
        </ModalBody>
      </ModalContent>
    </Modal>
  )
}

export default CreateItemModal
