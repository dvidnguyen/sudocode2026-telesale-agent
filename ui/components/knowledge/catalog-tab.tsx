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
        <div className="rounded-lg border">
          <Table className="table-fixed">
            <TableHeader>
              <TableRow>
                <TableHead className="w-36">Mã</TableHead>
                <TableHead className="w-[32%]">Tên</TableHead>
                <TableHead className="w-24">Loại</TableHead>
                <TableHead className="w-[26%]">Áp cho</TableHead>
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
                    <TableCell>
                      <Badge variant="secondary">{p.type}</Badge>
                    </TableCell>
                    <TableCell className="font-mono text-xs whitespace-normal">{p.applies_to.join(", ")}</TableCell>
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
        <div className="rounded-lg border">
          <Table className="table-fixed">
            <TableHeader>
              <TableRow>
                <TableHead className="w-40">SKU</TableHead>
                <TableHead>Tên</TableHead>
                <TableHead className="w-48">Nhóm</TableHead>
                <TableHead className="w-28 text-right">Giá niêm yết</TableHead>
                <TableHead className="w-20 text-right">Tồn</TableHead>
                <TableHead className="w-24 text-right">Biến thể</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {catalog.products.map((p) => (
                <TableRow key={p.sku}>
                  <TableCell className="font-mono text-xs">{p.sku}</TableCell>
                  <TableCell className="whitespace-normal">{p.name}</TableCell>
                  <TableCell className="text-xs text-muted-foreground">{p.category}</TableCell>
                  <TableCell className="text-right tabular-nums">{vnd(p.list_price_vnd)}</TableCell>
                  <TableCell className="text-right tabular-nums">{p.stock ?? "–"}</TableCell>
                  <TableCell className="text-right tabular-nums">{p.variants?.length ?? 0}</TableCell>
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
