"use client";

import { Resource } from "@/components/resource";

export default function Customers() {
  return (
    <Resource title="Customers" path="customers" fields={[
      { name: "name", label: "Name", required: true },
      { name: "email", label: "Email", type: "email", required: true },
      { name: "phone", label: "Phone" },
      { name: "company", label: "Company" },
      { name: "notes", label: "Notes" },
    ]} />
  );
}
