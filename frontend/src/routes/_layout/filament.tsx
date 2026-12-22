import { AddIcon, ArrowBackIcon, DeleteIcon, EditIcon } from "@chakra-ui/icons"
import {
  Badge,
  Box,
  Button,
  Link as ChakraLink,
  Container,
  Drawer,
  DrawerBody,
  DrawerCloseButton,
  DrawerContent,
  DrawerHeader,
  DrawerOverlay,
  Flex,
  HStack,
  Heading,
  IconButton,
  Input,
  Select,
  SkeletonText,
  Table,
  TableContainer,
  Tbody,
  Td,
  Text,
  Th,
  Thead,
  Tr,
  VStack,
} from "@chakra-ui/react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link, createFileRoute } from "@tanstack/react-router"
import { useState } from "react"

import {
  filamentsAdjustLocalStock,
  filamentsDeleteFilament,
  filamentsReadFilaments,
} from "../../client/sdk.gen"
import type {
  FilamentPublic,
  FilamentStockAdjustment,
  FilamentSupplierVariant,
} from "../../client/types.gen"
import FilamentModal from "../../components/Admin/FilamentModal"
import ImportFilamentsButton from "../../components/Admin/ImportFilamentsButton"
import useCustomToast from "../../hooks/useCustomToast"
import { handleError } from "../../utils"

export const Route = createFileRoute("/_layout/filament")({
  component: FilamentPage,
})

const availabilityLabels: Record<string, string> = {
  InStock: "In stock",
  OutOfStock: "Out of stock",
  SoldOut: "Sold out",
  LimitedAvailability: "Limited availability",
  PreOrder: "Pre-order",
  PreSale: "Pre-sale",
  BackOrder: "Backorder",
  Discontinued: "Discontinued",
  NotListed: "No longer listed",
}

type Option = NonNullable<FilamentStockAdjustment["variant"]>

const OPTIONS: [Option, string][] = [
  ["spool", "With spool"],
  ["refill", "Refill"],
]

const supplierOptions = (filament: FilamentPublic) =>
  OPTIONS.flatMap(([kind, label]) => {
    const option = filament.supplier_variants?.[kind]
    return option ? [{ kind, label, option }] : []
  })

const localCount = (filament: FilamentPublic, kind: Option) =>
  (kind === "refill" ? filament.refills : filament.spools) ?? 0

function AvailabilityBadge({ option }: { option: FilamentSupplierVariant }) {
  return (
    <Badge
      colorScheme={
        option.availability === "InStock"
          ? "green"
          : ["OutOfStock", "SoldOut"].includes(option.availability)
            ? "red"
            : "gray"
      }
    >
      {availabilityLabels[option.availability] ?? "Unknown"}
    </Badge>
  )
}

function FilamentPage() {
  const queryClient = useQueryClient()
  const showToast = useCustomToast()
  const [modalFilament, setModalFilament] = useState<FilamentPublic | null>(
    null,
  )
  const [isModalOpen, setIsModalOpen] = useState(false)
  const [details, setDetails] = useState<FilamentPublic | null>(null)
  const [search, setSearch] = useState("")
  const [stockFilter, setStockFilter] = useState("all")

  const { data, isPending, isError, refetch } = useQuery({
    queryKey: ["filaments"],
    queryFn: () => filamentsReadFilaments({ throwOnError: true }),
  })

  const spoolsMutation = useMutation({
    mutationFn: ({
      id,
      delta,
      variant,
    }: { id: string; delta: number; variant: Option }) =>
      filamentsAdjustLocalStock({
        path: { id },
        body: { delta, variant },
        throwOnError: true,
      }),
    onError: (err: unknown) => handleError(err, showToast),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["filaments"] }),
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) =>
      filamentsDeleteFilament({
        path: { id },
        throwOnError: true,
      }),
    onSuccess: () => {
      showToast("Success!", "Filament deleted successfully.", "success")
    },
    onError: (err: unknown) => handleError(err, showToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["filaments"] })
    },
  })

  const adjustSpools = (
    filament: FilamentPublic,
    delta: number,
    variant: Option = "spool",
  ) => {
    spoolsMutation.mutate({ id: filament.id, delta, variant })
  }

  const handleDelete = (filament: FilamentPublic) => {
    if (window.confirm(`Delete ${filament.colour} filament?`)) {
      deleteMutation.mutate(filament.id)
    }
  }

  const openModal = (filament: FilamentPublic | null) => {
    setModalFilament(filament)
    setIsModalOpen(true)
  }

  const filaments = (data?.data ?? []).filter((filament) => {
    const matchesSearch = [
      filament.colour,
      filament.material,
      filament.manufacturer,
      filament.product_name,
      filament.supplier_colour_code,
    ].some((value) => value?.toLowerCase().includes(search.toLowerCase()))
    return (
      matchesSearch &&
      (stockFilter !== "local" ||
        (filament.spools ?? 0) > 0 ||
        (filament.refills ?? 0) > 0) &&
      (stockFilter !== "eu" ||
        supplierOptions(filament).some(
          ({ option }) => option.availability === "InStock",
        ))
    )
  })

  return (
    <Container maxW="container.xl" py={8}>
      <Flex
        mb={6}
        gap={4}
        direction={{ base: "column", md: "row" }}
        align="center"
        justify="space-between"
      >
        <Heading size="lg">Filament Inventory</Heading>
        <Flex gap={2} wrap="wrap">
          <Button
            as={Link}
            to="/suadmin"
            variant="ghost"
            leftIcon={<ArrowBackIcon />}
          >
            Admin
          </Button>
          <ImportFilamentsButton />
          <Button
            variant="primary"
            leftIcon={<AddIcon />}
            onClick={() => openModal(null)}
          >
            Add Filament
          </Button>
        </Flex>
      </Flex>

      <Text mb={4} color="gray.500">
        Bambu Lab EU availability and local UBDM stock are tracked separately.
        Each colour has one row, with its own local quantity for spools and
        refills. Supplier stock and hex codes reflect the last successful
        refresh.
      </Text>
      <Flex gap={3} mb={6} direction={{ base: "column", sm: "row" }}>
        <Input
          aria-label="Search filament"
          placeholder="Search colour, material or manufacturer"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <Select
          aria-label="Filter stock"
          maxW={{ sm: "250px" }}
          value={stockFilter}
          onChange={(event) => setStockFilter(event.target.value)}
        >
          <option value="all">All filament</option>
          <option value="local">In stock at UBDM</option>
          <option value="eu">In stock at Bambu EU</option>
        </Select>
      </Flex>

      {isError ? (
        <Box role="alert">
          <Text>Could not load filament inventory.</Text>
          <Button onClick={() => refetch()} mt={2}>
            Retry
          </Button>
        </Box>
      ) : isPending ? (
        <SkeletonText noOfLines={6} spacing={4} />
      ) : filaments.length === 0 ? (
        <Text color="gray.500">
          {data?.count
            ? "No filament matches these filters."
            : "No filament yet. Import Bambu EU stock or add filament manually."}
        </Text>
      ) : (
        <TableContainer>
          <Table size={{ base: "sm", md: "md" }}>
            <Thead>
              <Tr>
                <Th>Filament</Th>
                <Th>Bambu EU stock</Th>
                <Th>Local UBDM stock</Th>
                <Th isNumeric>Price (EUR)</Th>
                <Th>Details</Th>
                <Th width="1%" />
                <Th width="1%" />
              </Tr>
            </Thead>
            <Tbody>
              {filaments.map((filament) => {
                const options = supplierOptions(filament)
                const stockRows: [Option, string | null][] =
                  filament.supplier_colour_code ? OPTIONS : [["spool", null]]
                return (
                  <Tr key={filament.id}>
                    <Td>
                      <HStack>
                        <Box
                          w="20px"
                          h="20px"
                          flexShrink={0}
                          borderRadius="md"
                          border="1px solid"
                          borderColor="gray.200"
                          bg={filament.colour_hex ?? "transparent"}
                        />
                        <Box whiteSpace="normal" minW="150px">
                          <Text fontWeight="semibold">{filament.colour}</Text>
                          <Text fontSize="sm">
                            {filament.manufacturer} ·{" "}
                            {filament.product_name ?? filament.material}
                          </Text>
                          {filament.supplier_colour_code && (
                            <Text fontSize="sm" color="gray.500">
                              Bambu colour {filament.supplier_colour_code}
                            </Text>
                          )}
                        </Box>
                      </HStack>
                    </Td>
                    <Td>
                      {options.length ? (
                        <Box>
                          <VStack align="start" spacing={1}>
                            {options.map(({ kind, label, option }) => (
                              <HStack key={kind} spacing={2}>
                                <Text fontSize="sm" minW="72px">
                                  {label}
                                </Text>
                                <AvailabilityBadge option={option} />
                              </HStack>
                            ))}
                          </VStack>
                          {filament.supplier_checked_at && (
                            <Text fontSize="xs" color="gray.500" mt={1}>
                              Checked{" "}
                              {new Date(
                                filament.supplier_checked_at,
                              ).toLocaleString()}
                            </Text>
                          )}
                        </Box>
                      ) : (
                        <Text fontSize="sm" color="gray.500">
                          Not linked
                        </Text>
                      )}
                    </Td>
                    <Td>
                      <VStack align="start" spacing={3}>
                        {stockRows.map(([kind, label]) => {
                          const count = localCount(filament, kind)
                          const name = `${filament.colour}${
                            label ? ` ${label.toLowerCase()}` : ""
                          }`
                          return (
                            <VStack
                              key={kind}
                              align="start"
                              spacing={1}
                              role="group"
                              aria-label={`${label ?? "Local"} stock`}
                            >
                              {label && (
                                <Text fontSize="xs" color="gray.500">
                                  {label}
                                </Text>
                              )}
                              <Badge colorScheme={count > 0 ? "green" : "gray"}>
                                {count > 0
                                  ? `${count} ${
                                      kind === "refill" ? "refills" : "spools"
                                    } at UBDM`
                                  : "Not in stock locally"}
                              </Badge>
                              <HStack spacing={1}>
                                <Button
                                  size="xs"
                                  aria-label={`Add 1 of ${name}`}
                                  onClick={() =>
                                    adjustSpools(filament, 1, kind)
                                  }
                                  isDisabled={spoolsMutation.isPending}
                                >
                                  Add 1 locally
                                </Button>
                                <Button
                                  size="xs"
                                  aria-label={`Use half of ${name}`}
                                  onClick={() =>
                                    adjustSpools(filament, -0.5, kind)
                                  }
                                  isDisabled={
                                    count <= 0 || spoolsMutation.isPending
                                  }
                                >
                                  −0.5
                                </Button>
                                <Button
                                  size="xs"
                                  aria-label={`Add half of ${name}`}
                                  onClick={() =>
                                    adjustSpools(filament, 0.5, kind)
                                  }
                                  isDisabled={spoolsMutation.isPending}
                                >
                                  +0.5
                                </Button>
                              </HStack>
                            </VStack>
                          )
                        })}
                      </VStack>
                    </Td>
                    <Td isNumeric>
                      {options.length ? (
                        <VStack align="end" spacing={1}>
                          {options.map(({ kind, label, option }) => (
                            <Box key={kind}>
                              <Text fontSize="sm">
                                {label} €{option.price.toFixed(2)}
                              </Text>
                              <ChakraLink
                                href={option.purchase_url}
                                isExternal
                                fontSize="sm"
                                color="blue.500"
                              >
                                Buy {label.toLowerCase()} from EU
                              </ChakraLink>
                            </Box>
                          ))}
                        </VStack>
                      ) : (
                        <>
                          {filament.price != null
                            ? `€${filament.price.toFixed(2)}`
                            : "—"}
                          {filament.purchase_url ? (
                            <ChakraLink
                              display="block"
                              href={filament.purchase_url}
                              isExternal
                              fontSize="sm"
                              color="blue.500"
                            >
                              Buy
                            </ChakraLink>
                          ) : null}
                        </>
                      )}
                    </Td>
                    <Td>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => setDetails(filament)}
                      >
                        Details
                      </Button>
                    </Td>
                    <Td>
                      <IconButton
                        aria-label="Edit filament"
                        icon={<EditIcon />}
                        size="sm"
                        variant="ghost"
                        onClick={() => openModal(filament)}
                      />
                    </Td>
                    <Td>
                      <IconButton
                        aria-label="Delete filament"
                        icon={<DeleteIcon />}
                        size="sm"
                        variant="ghost"
                        colorScheme="red"
                        onClick={() => handleDelete(filament)}
                      />
                    </Td>
                  </Tr>
                )
              })}
            </Tbody>
          </Table>
        </TableContainer>
      )}

      <Drawer
        isOpen={details !== null}
        onClose={() => setDetails(null)}
        size="lg"
      >
        <DrawerOverlay />
        <DrawerContent>
          <DrawerCloseButton />
          <DrawerHeader>Filament details — {details?.colour}</DrawerHeader>
          <DrawerBody>
            {details && (
              <VStack align="stretch" spacing={4}>
                <Box>
                  <Text>
                    {details.manufacturer} ·{" "}
                    {details.product_name ?? details.material}
                  </Text>
                  {details.supplier_colour_code && (
                    <Text>Bambu colour: {details.supplier_colour_code}</Text>
                  )}
                  <Text>Local UBDM stock: {details.spools ?? 0} spools</Text>
                  {details.supplier_colour_code && (
                    <Text>Local UBDM refills: {details.refills ?? 0}</Text>
                  )}
                  {supplierOptions(details).map(({ kind, label, option }) => (
                    <Text key={kind}>
                      {label} ({option.name}): EU variant ID {option.sku}
                    </Text>
                  ))}
                  {details.supplier_checked_at && (
                    <Text>
                      Last checked:{" "}
                      {new Date(details.supplier_checked_at).toLocaleString()}
                    </Text>
                  )}
                </Box>
                {details.supplier_data ? (
                  <>
                    <Heading size="sm">Supplier details (EU)</Heading>
                    <Text fontSize="sm" color="gray.500">
                      Full product and variant data from the last successful
                      import.
                    </Text>
                    <Box
                      as="pre"
                      fontSize="xs"
                      p={4}
                      borderWidth="1px"
                      borderRadius="md"
                      whiteSpace="pre-wrap"
                      overflowWrap="anywhere"
                    >
                      {JSON.stringify(details.supplier_data, null, 2)}
                    </Box>
                  </>
                ) : (
                  <Text color="gray.500">
                    This filament was added manually.
                  </Text>
                )}
              </VStack>
            )}
          </DrawerBody>
        </DrawerContent>
      </Drawer>

      <FilamentModal
        isOpen={isModalOpen}
        onClose={() => {
          setIsModalOpen(false)
          setModalFilament(null)
        }}
        filament={modalFilament}
      />
    </Container>
  )
}
