import { Ionicons } from "@expo/vector-icons";
import React from "react";
import { Pressable, StyleSheet, View } from "react-native";
import { formatOfficialDate } from "../lib/format";
import { sourceLine } from "../lib/invoices";
import { formatMoney } from "../lib/memberArea";
import type { Invoice } from "../lib/memberDocuments";
import type { InvoiceTransfer as InvoiceTransferData } from "../lib/epcQr";
import { colors, radius, typeScale } from "../theme";
import { TransferLines, TransferQr } from "./InvoiceTransfer";
import { Body, Muted } from "./Text";

/**
 * Eine Zeile je Beleg (#320): Nummer, Vorgang, Betrag, Stand - Tippen öffnet das PDF.
 * Dieselbe Zeile in „Meine Mitgliedschaft“ und „Meine Rechnungen“, keine zwei Listen.
 */
export function InvoiceList({
  invoices,
  currency,
  busyKey,
  onOpen,
  transferFor,
}: {
  invoices: Invoice[];
  currency?: string;
  busyKey: string | null;
  onOpen: (invoice: Invoice) => void;
  /** Zahlungsangaben (#1244): bei einer offenen Rechnung die Überweisung zum Kopieren - nur in „Meine Rechnungen“. */
  transferFor?: (invoice: Invoice) => InvoiceTransferData | null | undefined;
}) {
  return (
    <>
      {invoices.map((invoice) => {
        const transfer = transferFor?.(invoice) || null;
        const row = (
          <Pressable
            key={invoice.key}
            onPress={() => onOpen(invoice)}
            disabled={busyKey === invoice.key}
            accessibilityRole="button"
            accessibilityLabel={`${invoice.type_label} ${invoice.ref} öffnen`}
            testID={`invoice-${invoice.key}`}
            style={({ pressed }) => [transfer ? styles.invoiceInner : styles.invoice, pressed && styles.pressed]}
          >
            <Ionicons name={busyKey === invoice.key ? "hourglass-outline" : "document-text-outline"} color={colors.gold} size={20} />
            <View style={styles.text}>
              <Body style={styles.title}>{invoice.type_label} {invoice.ref}</Body>
              <Muted>{[sourceLine(invoice), invoice.date ? formatOfficialDate(invoice.date) : ""].filter(Boolean).join(" · ")}</Muted>
            </View>
            <View style={styles.right}>
              <Body style={styles.amount}>{formatMoney(invoice.total, currency)}</Body>
              <InvoiceBadge invoice={invoice} />
            </View>
          </Pressable>
        );
        if (!transfer) return row;
        // Mit Zahlungsangaben: Rechnung oben (Tippen öffnet das PDF), darunter Kopieren und der Code für ein zweites Gerät.
        return (
          <View key={invoice.key} style={[styles.invoice, styles.withTransfer]} testID={`invoice-card-${invoice.key}`}>
            {row}
            <TransferLines invoiceKey={invoice.key} transfer={transfer} />
            <TransferQr invoiceKey={invoice.key} transfer={transfer} />
          </View>
        );
      })}
    </>
  );
}

function InvoiceBadge({ invoice }: { invoice: Invoice }) {
  const color = invoice.status === "paid" ? colors.success : invoice.overdue ? colors.live : colors.cyan;
  return (
    <View style={[styles.badge, { borderColor: color }]}>
      <Muted style={[styles.badgeText, { color }]}>{invoice.status_label}</Muted>
    </View>
  );
}

const styles = StyleSheet.create({
  invoice: {
    alignItems: "center",
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 12,
    padding: 12,
  },
  withTransfer: {
    alignItems: "stretch",
    flexDirection: "column",
    gap: 10,
  },
  invoiceInner: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12,
  },
  text: {
    flex: 1,
    gap: 2,
    minWidth: 0,
  },
  title: {
    fontWeight: "900",
  },
  right: {
    alignItems: "flex-end",
    gap: 4,
  },
  amount: {
    fontWeight: "900",
  },
  badge: {
    borderRadius: radius.lg,
    borderWidth: 1,
    paddingHorizontal: 7,
    paddingVertical: 3,
  },
  badgeText: {
    fontSize: typeScale.label,
    fontWeight: "900",
  },
  pressed: {
    opacity: 0.72,
  },
});
