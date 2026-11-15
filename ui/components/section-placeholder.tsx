import { Construction } from "lucide-react"

import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"

// Placeholder for a sidebar section whose content is not built yet.
export function SectionPlaceholder({ title }: { title: string }) {
  return (
    <Empty className="flex-1">
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <Construction />
        </EmptyMedia>
        <EmptyTitle>{title}</EmptyTitle>
        <EmptyDescription>Chưa có nội dung. Spec nghiệp vụ của mục này đang được viết.</EmptyDescription>
      </EmptyHeader>
    </Empty>
  )
}
