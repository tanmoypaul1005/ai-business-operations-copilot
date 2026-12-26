"use client";

import { Resource } from "@/components/resource";

export default function Products() {
  return (
    <Resource title="Products" path="products" fields={[
      { name: "sku", label: "SKU", required: true },
      { name: "name", label: "Name", required: true },
      { name: "category", label: "Category" },
      { name: "price", label: "Price", type: "number", required: true },
      { name: "stock", label: "Stock", type: "number", required: true },
      { name: "description", label: "Description" },
    ]} />
  );
}
