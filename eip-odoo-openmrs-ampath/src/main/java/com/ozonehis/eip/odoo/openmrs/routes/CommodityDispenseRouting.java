/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.routes;

import static com.ozonehis.eip.odoo.openmrs.processors.CommodityDispenseProcessor.HEADER_DISPENSE_UUID;
import static com.ozonehis.eip.odoo.openmrs.processors.CommodityDispenseProcessor.HEADER_OPERATION;

import com.ozonehis.eip.odoo.openmrs.processors.CommodityDispenseProcessor;
import lombok.Setter;
import org.apache.camel.LoggingLevel;
import org.apache.camel.builder.RouteBuilder;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

/**
 * Listens for {@code commodity_dispense} DB events (orderexpansion module) and syncs commodity
 * dispenses to Odoo stock. There is no FHIR resource for a commodity dispense, so the row is read
 * straight from the OpenMRS database, with the uuids the Odoo inventory API needs.
 *
 * <p>Register it as a {@code db-event.destinations} endpoint and add {@code commodity_dispense} to
 * {@code eip.watchedTables} (see application.properties / docker-compose).
 */
@Setter
@Component
public class CommodityDispenseRouting extends RouteBuilder {

    public static final String DB_EVENT_ENDPOINT = "direct:commodity-dispense-to-stock";

    static final String LOAD_DISPENSE_SQL = "SELECT cd.status, cd.voided, cd.quantity, cd.batch_number,"
            + " qu.uuid AS quantity_units_uuid, c.uuid AS concept_uuid, p.uuid AS patient_uuid,"
            + " l.uuid AS location_uuid"
            + " FROM commodity_dispense cd"
            + " JOIN orders o ON o.order_id = cd.order_id"
            + " JOIN concept c ON c.concept_id = o.concept_id"
            + " JOIN person p ON p.person_id = cd.patient_id"
            + " JOIN location l ON l.location_id = cd.location_id"
            + " LEFT JOIN concept qu ON qu.concept_id = cd.quantity_units"
            + " WHERE cd.uuid = :#" + HEADER_DISPENSE_UUID;

    @Autowired
    private CommodityDispenseProcessor commodityDispenseProcessor;

    @Override
    public void configure() {
        // spotless:off
        from(DB_EVENT_ENDPOINT)
                .routeId("commodity-dispense-db-event")
                .filter(simple("${exchangeProperty.event.snapshot} == false"))
                .filter(simple("${exchangeProperty.event.tableName} == 'commodity_dispense'"))
                .log(LoggingLevel.INFO, "Processing commodity_dispense DB event ${exchangeProperty.event.identifier}")
                .setHeader(HEADER_DISPENSE_UUID, simple("${exchangeProperty.event.identifier}"))
                .setHeader(HEADER_OPERATION, simple("${exchangeProperty.event.operation}"))
                .setBody(constant(""))
                // A deleted row loads nothing; the processor then reverses any prior picking.
                .to("sql:" + LOAD_DISPENSE_SQL + "?dataSource=#openmrsDataSource")
                .log(LoggingLevel.INFO, "Syncing commodity dispense ${header." + HEADER_DISPENSE_UUID + "} to Odoo stock")
                .process(commodityDispenseProcessor);
        // spotless:on
    }
}
