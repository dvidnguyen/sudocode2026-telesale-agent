"use client"

import { Badge } from "@/components/ui/badge"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { vnd } from "@/lib/format"
import type { Catalog } from "@/lib/types"

// Tab Catalog & KM: what the mock tools answer from (read-only). Promotion status is relative to the reference date.
export function CatalogTab({ catalog }: { catalog: Catalog }) {
  const ref = catalog.inventory.reference_date
  return (
    <div className="flex flex-col gap-4">
      <section className="flex flex-col gap-2">
        <h3 className="text-sm font-semibold">Khuyến mãi · {catalog.promotions.length} · so với ngày tham chiếu {ref}</h3>
        <div className="pane overflow-hidden px-2 py-1.5">
          <Table className="table-fixed">
            <TableHeader>
              <TableRow>
                <TableHead className="w-36">Mã</TableHead>
                <TableHead>Tên</TableHead>
                <TableHead className="hidden w-44 md:table-cell">Loại</TableHead>
                <TableHead className="hidden w-[24%] lg:table-cell">Áp cho</TableHead>
                <TableHead className="w-44">Hiệu lực</TableHead>
                <TableHead className="w-24">Trạng thái</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {catalog.promotions.map((p) => {
                const active = p.start <= ref && ref <= p.end
                return (
                  <TableRow key={p.promo_code}>
                    <TableCell className="font-mono text-xs">{p.promo_code}</TableCell>
                    <TableCell className="whitespace-normal">{p.name}</TableCell>
                    <TableCell className="hidden md:table-cell">
                      <Badge variant="secondary">{p.type}</Badge>
                    </TableCell>
                    <TableCell className="hidden font-mono text-xs whitespace-normal lg:table-cell">{p.applies_to.join(", ")}</TableCell>
                    <TableCell className="text-xs tabular-nums">
                      {p.start} → {p.end}
                    </TableCell>
                    <TableCell>
                      <Badge variant={active ? "default" : "outline"}>{active ? "đang chạy" : p.end < ref ? "hết hạn" : "sắp chạy"}</Badge>
                    </TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
        </div>
      </section>
      <section className="flex flex-col gap-2">
        <h3 className="text-sm font-semibold">Sản phẩm · {catalog.products.length}</h3>
        <div className="pane overflow-hidden px-2 py-1.5">
          <Table className="table-fixed">
            <TableHeader>
              <TableRow>
                <TableHead className="w-44">SKU</TableHead>
                <TableHead>Tên</TableHead>
                <TableHead className="hidden w-44 lg:table-cell">Nhóm</TableHead>
                <TableHead className="w-28 text-right">Giá niêm yết</TableHead>
                <TableHead className="w-16 text-right">Tồn</TableHead>
                <TableHead className="hidden w-20 text-right md:table-cell">Biến thể</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {catalog.products.map((p) => (
                <TableRow key={p.sku}>
                  <TableCell className="font-mono text-xs">{p.sku}</TableCell>
                  <TableCell className="whitespace-normal">{p.name}</TableCell>
                  <TableCell className="hidden text-xs text-muted-foreground lg:table-cell">{p.category}</TableCell>
                  <TableCell className="text-right tabular-nums">{vnd(p.list_price_vnd)}</TableCell>
                  <TableCell className="text-right tabular-nums">{p.stock ?? "–"}</TableCell>
                  <TableCell className="hidden text-right tabular-nums md:table-cell">{p.variants?.length ?? 0}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
        <p className="text-xs text-muted-foreground">Tồn theo ngày: {catalog.inventory.rule}</p>
      </section>
    </div>
  )
}
