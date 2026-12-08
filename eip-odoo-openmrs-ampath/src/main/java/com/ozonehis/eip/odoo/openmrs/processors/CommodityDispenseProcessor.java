/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.processors;

import com.ozonehis.eip.odoo.openmrs.client.OdooInventoryClient;
import com.ozonehis.eip.odoo.openmrs.handlers.odoo.PartnerHandler;
import com.ozonehis.eip.odoo.openmrs.handlers.openmrs.PatientHandler;
import com.ozonehis.eip.odoo.openmrs.model.Partner;
import java.util.List;
import java.util.Map;
import lombok.Setter;
import lombok.extern.slf4j.Slf4j;
import org.apache.camel.CamelExecutionException;
import org.apache.camel.Exchange;
import org.apache.camel.Processor;
import org.apache.camel.ProducerTemplate;
import org.hl7.fhir.r4.model.Patient;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

/**
 * Syncs commodity dispenses (medical supplies, nutrition, ...) from the orderexpansion module's
 * {@code commodity_dispense} table to Odoo stock, the way {@link MedicationDispenseProcessor} does
 * for pharmacy dispenses.
 *
 * <p>The body is the row loaded by {@code CommodityDispenseRouting}: empty when the row is gone.
 * A COMPLETED dispense (handed over) takes its quantity out of Odoo stock; a voided or deleted one
 * reverses it. PENDING and DECLINED dispenses move no stock. The commodity's Odoo product is resolved
 * from the order concept uuid (Odoo {@code init.<uuid>} external ID), and the dispense uuid is sent as
 * {@code openmrs_order_id}, which makes repeated events for the same dispense idempotent in Odoo.
 */
@Slf4j
@Setter
@Component
public class CommodityDispenseProcessor implements Processor {

    /** Header with the dispense uuid, set by the route from the DB event. */
    public static final String HEADER_DISPENSE_UUID = "commodityDispenseUuid";

    /** Header with the DB event operation: c, u or d. */
    public static final String HEADER_OPERATION = "commodityDispenseOperation";

    enum Action {
        DISPENSE,
        REVERSE,
        SKIP
    }

    @Autowired
    private OdooInventoryClient odooInventoryClient;

    @Autowired
    private PatientHandler patientHandler;

    @Autowired
    private PartnerHandler partnerHandler;

    @Override
    public void process(Exchange exchange) {
        String dispenseUuid = exchange.getMessage().getHeader(HEADER_DISPENSE_UUID, String.class);
        String operation = exchange.getMessage().getHeader(HEADER_OPERATION, String.class);
        try {
            if (dispenseUuid == null || dispenseUuid.isBlank()) {
                throw new IllegalArgumentException("Commodity dispense uuid not found in the exchange headers.");
            }
            Map<String, Object> row = firstRow(exchange.getMessage().getBody());
            switch (decide(operation, row)) {
                case REVERSE -> {
                    log.info("Reversing Odoo stock for commodity dispense {} (operation={})", dispenseUuid, operation);
                    odooInventoryClient.reverse(dispenseUuid);
                }
                case DISPENSE -> {
                    DispensePayload payload = buildDispensePayload(dispenseUuid, row);
                    try (ProducerTemplate producerTemplate =
                            exchange.getContext().createProducerTemplate()) {
                        ensurePartnerForPatient(producerTemplate, payload.patientExternalId());
                    }
                    odooInventoryClient.dispense(
                            payload.productUuid(),
                            payload.quantity(),
                            payload.companyExternalId(),
                            dispenseUuid,
                            payload.patientExternalId(),
                            payload.lotName(),
                            payload.quantityUnitUuid());
                }
                case SKIP -> log.info(
                        "Skipping commodity dispense {}: status {} moves no stock", dispenseUuid, row.get("status"));
            }
        } catch (Exception e) {
            throw new CamelExecutionException("Error processing commodity dispense " + dispenseUuid, exchange, e);
        }
    }

    /**
     * What a DB event means for Odoo stock. Delete events, missing rows and voided rows reverse any
     * prior picking (Odoo answers not_found when there is none). Only COMPLETED rows dispense.
     */
    static Action decide(String operation, Map<String, Object> row) {
        if ("d".equals(operation) || row == null || isTrue(row.get("voided"))) {
            return Action.REVERSE;
        }
        return "COMPLETED".equals(asString(row.get("status"))) ? Action.DISPENSE : Action.SKIP;
    }

    static DispensePayload buildDispensePayload(String dispenseUuid, Map<String, Object> row) {
        Object quantity = row.get("quantity");
        if (!(quantity instanceof Number number) || number.doubleValue() <= 0) {
            throw new IllegalArgumentException(
                    "Commodity dispense " + dispenseUuid + " quantity must be greater than zero, was " + quantity);
        }
        return new DispensePayload(
                required(row, "concept_uuid", dispenseUuid),
                number.doubleValue(),
                required(row, "location_uuid", dispenseUuid),
                required(row, "patient_uuid", dispenseUuid),
                blankToNull(asString(row.get("batch_number"))),
                blankToNull(asString(row.get("quantity_units_uuid"))));
    }

    /**
     * Creates or updates the patient's Odoo partner so the picking shows their name and identifier,
     * as for pharmacy dispenses.
     */
    void ensurePartnerForPatient(ProducerTemplate producerTemplate, String patientUuid) {
        Patient patient = patientHandler.getPatientByPatientID(patientUuid);
        if (patient == null) {
            throw new IllegalStateException("OpenMRS patient not found for uuid " + patientUuid);
        }
        Partner partner = partnerHandler.createOrUpdatePartner(producerTemplate, patient);
        if (partner == null || partner.getPartnerId() <= 0) {
            throw new IllegalStateException("Failed to upsert Odoo partner for patient " + patientUuid);
        }
    }

    @SuppressWarnings("unchecked")
    static Map<String, Object> firstRow(Object body) {
        if (body instanceof List<?> rows && !rows.isEmpty() && rows.get(0) instanceof Map<?, ?> row) {
            return (Map<String, Object>) row;
        }
        return null;
    }

    private static String required(Map<String, Object> row, String column, String dispenseUuid) {
        String value = blankToNull(asString(row.get(column)));
        if (value == null) {
            throw new IllegalArgumentException("Commodity dispense " + dispenseUuid + " has no " + column);
        }
        return value;
    }

    /** MySQL booleans arrive as Boolean, or as a number for tinyint columns. */
    private static boolean isTrue(Object value) {
        if (value instanceof Boolean bool) {
            return bool;
        }
        if (value instanceof Number number) {
            return number.intValue() != 0;
        }
        return value != null && ("1".equals(value.toString()) || "true".equalsIgnoreCase(value.toString()));
    }

    private static String asString(Object value) {
        return value == null ? null : value.toString();
    }

    private static String blankToNull(String value) {
        return value == null || value.isBlank() ? null : value.trim();
    }

    record DispensePayload(
            String productUuid,
            double quantity,
            String companyExternalId,
            String patientExternalId,
            String lotName,
            String quantityUnitUuid) {}
}
