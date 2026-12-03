//
//  CreditsView.swift
//  SnowTracker1
//
//  Created by Alejandra Gonzalez on 2026-12-01.
//

import SwiftUI

// Pantalla de créditos y privacidad
struct CreditsView: View {
    @Environment(\.dismiss) private var dismiss  // para cerrar la pantalla

    var body: some View {
        NavigationStack {
            List {
                // Fuentes de los datos que usamos
                Section("Data sources") {
                    creditRow(
                        icon:
                            "point.topleft.down.to.point.bottomright.curvepath",
                        title: "Routes",
                        source: "Google Maps"
                    )
                    creditRow(
                        icon: "cloud.snow",
                        title: "Weather",
                        source:
                            "Environment and Climate Change Canada – MSC GeoMet (climate-daily)"
                    )
                    creditRow(
                        icon: "truck.box",
                        title: "Snow removal",
                        source:
                            "Planif-Neige via github.com/ludodefgh/planif-neige-public-api"
                    )
                    creditRow(
                        icon: "building.columns",
                        title: "City data",
                        source:
                            "© Ville de Montréal – Planif-Neige and Géobase double (CC BY 4.0)"
                    )
                    creditRow(
                        icon: "map",
                        title: "Map and place search",
                        source: "Apple Maps (MapKit)"
                    )
                }
  
                // Qué hacemos con los datos del usuario
                Section("Privacy") {
                    Label(
                        "Your location is only used to calculate routes.",
                        systemImage: "location"
                    )
                    Label(
                        "Only the start and destination are sent to our server and Google Maps to calculate routes.",
                        systemImage: "lock"
                    )
                    Label(
                        "We use public data. We don't create or sell any data.",
                        systemImage: "hand.raised"
                    )
                }

                // Aviso de seguridad
                Section("Important") {
                    Text(
                        "Snow and ice information is estimated and may not match real road conditions. Always travel carefully."
                    )
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                }

                Section {
                    Text("SnowTracker · Final iOS project · LaSalle College")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }
            .navigationTitle("About")
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
            }
        }
    }

    // Una fila con ícono, título y fuente
    func creditRow(icon: String, title: String, source: String) -> some View {
        Label {
            VStack(alignment: .leading, spacing: 2) {
                Text(title).bold()
                Text(source)
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
        } icon: {
            Image(systemName: icon)
        }
    }
}

#Preview { CreditsView() }
