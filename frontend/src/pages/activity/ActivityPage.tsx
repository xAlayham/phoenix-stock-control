import {
  Alert,
  Anchor,
  Button,
  Loader,
  Select,
  Stack,
  Table,
  Text,
  Title,
} from "@mantine/core";
import { useInfiniteQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { type AuditEntry, listAuditLog } from "../../api/audit";
import { errorMessage } from "../../api/errors";
import { useCan } from "../../auth/useMe";
import { formatDateTime } from "../../format";

const ENTITY_TYPES = [
  "item",
  "stock_ledger_entry",
  "customer",
  "delivery_note",
  "user",
  "unit",
];

export function ActivityPage() {
  const { t } = useTranslation();
  const can = useCan();
  const [entityType, setEntityType] = useState<string | null>(null);

  const log = useInfiniteQuery({
    queryKey: ["audit-log", { entityType }],
    queryFn: ({ pageParam }) =>
      listAuditLog({
        entityType: entityType ?? undefined,
        beforeId: pageParam,
      }),
    initialPageParam: undefined as number | undefined,
    getNextPageParam: (lastPage) => lastPage.next_before_id ?? undefined,
    enabled: can("audit_log.view"),
  });
  const rows = log.data?.pages.flatMap((page) => page.items) ?? [];

  if (!can("audit_log.view")) {
    return <Alert color="red" title={t("errors.codes.permission_denied")} />;
  }

  return (
    <Stack>
      <Title order={2}>{t("nav.activity")}</Title>
      <Select
        label={t("activity.filter")}
        placeholder={t("activity.everything")}
        clearable
        w={260}
        value={entityType}
        onChange={setEntityType}
        data={ENTITY_TYPES.map((type) => ({
          value: type,
          label: t(`activity.types.${type}`),
        }))}
      />

      {log.isPending ? (
        <Loader />
      ) : log.isError ? (
        <Alert color="red" title={errorMessage(t, log.error)}>
          <Button
            variant="light"
            color="red"
            size="xs"
            onClick={() => void log.refetch()}
          >
            {t("common.retry")}
          </Button>
        </Alert>
      ) : rows.length === 0 ? (
        <Text c="dimmed">{t("activity.empty")}</Text>
      ) : (
        <>
          <ActivityTable entries={rows} />
          {log.hasNextPage && (
            <Button
              variant="default"
              onClick={() => void log.fetchNextPage()}
              loading={log.isFetchingNextPage}
              style={{ alignSelf: "center" }}
            >
              {t("common.loadMore")}
            </Button>
          )}
        </>
      )}
    </Stack>
  );
}

function ActivityTable({ entries }: { entries: AuditEntry[] }) {
  const { t, i18n } = useTranslation();
  return (
    <Table.ScrollContainer minWidth={760}>
      <Table>
        <Table.Thead>
          <Table.Tr>
            {/* What happened comes second, so a phone shows it without scrolling. */}
            <Table.Th>{t("activity.columns.when")}</Table.Th>
            <Table.Th>{t("activity.columns.what")}</Table.Th>
            <Table.Th>{t("activity.columns.who")}</Table.Th>
            <Table.Th>{t("activity.columns.record")}</Table.Th>
            <Table.Th>{t("activity.columns.details")}</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {entries.map((entry) => (
            <Table.Tr key={entry.id}>
              <Table.Td style={{ whiteSpace: "nowrap" }}>
                {formatDateTime(entry.occurred_at, i18n.language)}
              </Table.Td>
              <Table.Td>
                {t(`activity.actions.${entry.action.replace(".", "_")}`, {
                  defaultValue: entry.action,
                })}
              </Table.Td>
              <Table.Td>
                <bdi>{entry.actor?.display_name ?? t("activity.system")}</bdi>
              </Table.Td>
              <Table.Td style={{ whiteSpace: "nowrap" }}>
                <RecordLink entry={entry} />
              </Table.Td>
              <Table.Td>
                <Details entry={entry} />
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  );
}

/** Where to see the record now, if it still has a page. */
function linkTo(entry: AuditEntry): string | null {
  if (entry.entity_id === null || entry.action === "delivery_note.deleted")
    return null;
  if (entry.entity_type === "item") return `/items/${entry.entity_id}`;
  if (entry.entity_type === "delivery_note")
    return `/delivery-notes/${entry.entity_id}`;
  if (
    entry.entity_type === "stock_ledger_entry" &&
    typeof entry.after?.item_id === "number"
  ) {
    return `/items/${entry.after.item_id}`;
  }
  return null;
}

function RecordLink({ entry }: { entry: AuditEntry }) {
  const { t } = useTranslation();
  if (entry.entity_id === null) return <Text c="dimmed">—</Text>;
  const label = `${t(`activity.types.${entry.entity_type}`)} #${entry.entity_id}`;
  const to = linkTo(entry);
  return to ? (
    <Anchor component={Link} to={to} size="sm">
      {label}
    </Anchor>
  ) : (
    <Text size="sm">{label}</Text>
  );
}

// For a new or deleted record, the fields that say what it was.
const SUMMARY_FIELDS = [
  "code",
  "name_en",
  "name",
  "po_number",
  "username",
  "quantity",
  "unit_cost",
  "note",
  "reason",
];

function show(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

/** Edits as "field: old → new"; new or deleted records by their main fields. */
function Details({ entry }: { entry: AuditEntry }) {
  const { before, after } = entry;
  let lines: string[];
  if (before && after) {
    lines = Object.keys(after).map(
      (key) => `${key}: ${show(before[key])} → ${show(after[key])}`,
    );
  } else {
    const data = after ?? before ?? {};
    lines = SUMMARY_FIELDS.filter((key) => key in data).map(
      (key) => `${key}: ${show(data[key])}`,
    );
  }
  return (
    <Stack gap={0}>
      {lines.map((line) => (
        <Text key={line} size="xs" style={{ wordBreak: "break-word" }}>
          <bdi>{line}</bdi>
        </Text>
      ))}
    </Stack>
  );
}
