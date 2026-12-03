//
//  ContentView.swift
//  SnowTracker1
//
//  Created by Alejandra Gonzalez on 2026-11-05.
//

import MapKit
import SwiftUI

struct ContentView: View {

    // Server adress Hieu's.
    let serverURL = "https://snowtracker-j3jq.onrender.com/api/v1/routes"

    @State private var routes: [Route] = []  // rutas que vienen del JSON
    @State private var selectedId = "A"
    // ruta elegida antes
    @State private var previousId: String? = nil
    // comparaciones del servidor
    @State private var comparisons: [Comparison] = []
    // punto de inicio (por ahora fijo depues sera el gps)
    @State private var start = Coordinate(
        latitude: 45.4919,
        longitude: -73.5812
    )
    @State private var destination = Coordinate(
        latitude: 45.5048,
        longitude: -73.6138
    )
    @State private var destinationText = ""
    @State private var isLoading = false  // true mientras espera al servidor
    @State private var statusText = ""  // "Live data" o "Demo data"
    @State private var requestCount = 0

    @State private var position: MapCameraPosition = .region(
        MKCoordinateRegion(
            center: CLLocationCoordinate2D(
                latitude: 45.498,
                longitude: -73.579
            ),
            span: MKCoordinateSpan(latitudeDelta: 0.03, longitudeDelta: 0.03)
        )
    )

    @State private var showCredits = false

    @State private var locationManager = CLLocationManager()  // allow location

    var body: some View {
        Map(position: $position) {
            // La ruta elegida se dibuja al final para que quede encima
            ForEach(routes.filter { $0.id != selectedId }) { route in
                MapPolyline(coordinates: points(of: route))
                    .stroke(
                        Color.gray.opacity(0.5),
                        style: StrokeStyle(
                            lineWidth: 5,
                            lineCap: .round,
                            lineJoin: .round
                        )
                    )
            }

            // Ruta elegida: borde blanco + color encima
            if let route = selectedRoute {
                MapPolyline(coordinates: points(of: route))
                    .stroke(
                        .white,
                        style: StrokeStyle(
                            lineWidth: 11,
                            lineCap: .round,
                            lineJoin: .round
                        )
                    )
                MapPolyline(coordinates: points(of: route))
                    .stroke(
                        color(for: route.id),
                        style: StrokeStyle(
                            lineWidth: 7,
                            lineCap: .round,
                            lineJoin: .round
                        )
                    )

                // Punto de inicio y destino
                if let start = points(of: route).first,
                    let end = points(of: route).last
                {
                    Annotation("Start", coordinate: start) {
                        Circle()
                            .fill(.blue)
                            .frame(width: 16, height: 16)
                            .overlay(Circle().stroke(.white, lineWidth: 3))
                    }
                    Marker("Destination", coordinate: end)
                }
            }
        }

        //Barra de busqueda
        .safeAreaInset(edge: .top) {
            VStack(spacing: 6) {
                HStack {
                    Image(systemName: "magnifyingglass")
                        .foregroundStyle(.secondary)
                    TextField("where to?", text: $destinationText)
                        .submitLabel(.search)
                        .onSubmit { Task { await searchDestination() } }
                    if isLoading {
                        ProgressView()
                    }

                    // Botón para volver a centrar las rutas
                    Button {
                        fitRoutes()
                    } label: {
                        Image(systemName: "scope")
                    }
                    .accessibilityLabel("Show all routes")
                    // Botón para abrir créditos y privacidad
                    Button {
                        showCredits = true
                    } label: {
                        Image(systemName: "info.circle")
                    }
                    .accessibilityLabel("About and privacy")
                }
                .padding(14)
                .background(.white, in: RoundedRectangle(cornerRadius: 16))
                .shadow(color: .black.opacity(0.15), radius: 10, y: 4)

                // Indica si los datos son reales o de prueba
                if !statusText.isEmpty {
                    Text(statusText)
                        .font(.caption2).bold()
                        .padding(.horizontal, 8)
                        .padding(.vertical, 3)
                        .background(.white.opacity(0.9), in: Capsule())
                }
            }
            .padding(.horizontal, 16)
        }

        //buttons in the button
        .safeAreaInset(edge: .bottom) {
            VStack(spacing: 14) {
                if let route = selectedRoute {
                    detailCard(for: route)
                }

                HStack(spacing: 8) {
                    ForEach(routes) { route in
                        Button {
                            if route.id != selectedId {
                                previousId = selectedId
                                selectedId = route.id
                            }
                        } label: {
                            VStack(spacing: 2) {
                                Text(route.id).bold()
                                Text(formatDuration(route.durationMinutes))
                                    .lineLimit(1)
                                    .minimumScaleFactor(0.7)
                                Text(route.iceRisk).font(.caption)
                            }
                            .frame(maxWidth: .infinity)
                        }
                        .buttonStyle(.borderedProminent)
                        .tint(
                            route.id == selectedId
                                ? color(for: route.id) : .gray
                        )
                    }
                }
            }
            .padding()
            .background(.white)
        }
        .task {
            await getUserLocation()  // primero, dónde está el usuario
            await loadFromServer()  // después, pedir las rutas desde ahí
        }
        .onChange(of: selectedId) { fitRoutes() }  // centrar al cambiar de ruta
        .sheet(isPresented: $showCredits) {
            CreditsView()
        }
    }

    // Manda inicio y destino al servidor (POST) y guarda las rutas que responde
    func loadFromServer() async {
        guard let url = URL(string: serverURL) else {
            loadDemo()
            return
        }

        isLoading = true
        defer { isLoading = false }
        requestCount += 1
        let myRequest = requestCount

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 90  // Render puede tardar en despertar

        do {
            request.httpBody = try JSONEncoder().encode(
                RouteRequest(start: start, destination: destination)
            )

            let (data, response) = try await URLSession.shared.data(
                for: request
            )

            // Si mientras esperaba se hizo otra búsqueda, ignorar esta respuesta vieja
            guard myRequest == requestCount else { return }

            if let http = response as? HTTPURLResponse,
                !(200...299).contains(http.statusCode)
            {
                print("El servidor respondió con código", http.statusCode)
                print(String(data: data, encoding: .utf8) ?? "")
                // Leer el mensaje del servidor para mostrarlo al usuario
                let message =
                    (try? JSONDecoder().decode(ServerError.self, from: data))?
                    .detail
                    ?? "Server error \(http.statusCode)"
                loadDemo()
                statusText = message
                return
            }

            let decoder = JSONDecoder()
            decoder.keyDecodingStrategy = .convertFromSnakeCase
            let result = try decoder.decode(RouteResponse.self, from: data)

            routes = result.routes
            comparisons = result.comparisons ?? []
            selectedId = result.routes.first?.id ?? "A"
            previousId = nil
            fitRoutes()
            statusText = "Live data"
        } catch {
            print("Error con el servidor:", error)
            loadDemo()
        }
    }

    // Pide permiso y usa la ubicación actual como punto de inicio
    func getUserLocation() async {
        locationManager.requestWhenInUseAuthorization()
        do {
            for try await update in CLLocationUpdate.liveUpdates() {
                // Si el usuario no da permiso, seguimos con el punto fijo
                if update.authorizationDenied
                    || update.authorizationDeniedGlobally
                {
                    print("Ubicación no permitida, usando el punto fijo")
                    break
                }
                if let loc = update.location {
                    let lat = loc.coordinate.latitude
                    let lon = loc.coordinate.longitude
                    // Solo usar el GPS si está dentro de Montréal (si no, queda el punto fijo)
                    if (45.40...45.71).contains(lat)
                        && (-73.98 ... -73.47).contains(lon)
                    {
                        start = Coordinate(latitude: lat, longitude: lon)
                    } else {
                        print(
                            "Ubicación fuera de Montréal, usando el punto fijo"
                        )
                    }
                    break  // solo necesitamos la primera ubicación
                }
            }
        } catch {
            print("Error de ubicación:", error)
        }
    }

    // Busca el lugar que escribió el usuario y pide rutas nuevas hacia ahí
    func searchDestination() async {
        let request = MKLocalSearch.Request()
        request.naturalLanguageQuery = destinationText
        request.region = MKCoordinateRegion(
            center: CLLocationCoordinate2D(
                latitude: 45.5019,
                longitude: -73.5674
            ),
            span: MKCoordinateSpan(latitudeDelta: 0.3, longitudeDelta: 0.3)
        )
        do {
            let response = try await MKLocalSearch(request: request).start()
            if let place = response.mapItems.first {
                let c = place.placemark.coordinate
                destination = Coordinate(
                    latitude: c.latitude,
                    longitude: c.longitude
                )
                await loadFromServer()
            }
        } catch {
            print("No encontré ese lugar:", error)
        }
    }

    // Lee Demo_Response.json y guarda las rutas
    func loadDemo() {
        guard
            let url = Bundle.main.url(
                forResource: "Demo_Response",
                withExtension: "json"
            ),
            let data = try? Data(contentsOf: url)
        else {
            print("No encontré Demo_Response.json")
            return
        }
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        do {
            let result = try decoder.decode(RouteResponse.self, from: data)
            routes = result.routes
            comparisons = result.comparisons ?? []
            statusText = "Demo data (server not reached)"
            fitRoutes()
        } catch {
            print("Error leyendo el JSON:", error)
        }
    }

    // Un color por ruta
    func color(for id: String) -> Color {
        switch id {
        case "A": return .blue
        case "B": return .orange
        case "C": return .teal
        default: return .purple
        }
    }

    // La ruta elegida
    var selectedRoute: Route? {
        routes.first { $0.id == selectedId }
    }

    // Busca la comparación entre la ruta anterior y la actual
    var currentComparison: Comparison? {
        guard let prev = previousId else { return nil }
        return comparisons.first {
            $0.baselineRouteId == prev && $0.candidateRouteId == selectedId
        }
    }

    // Cuadro con la comparación
    func comparisonRow(_ c: Comparison) -> some View {
        // Redondear los segundos a minutos (179 s -> 3 min)
        let minutes = Int((Double(c.durationDifferenceSeconds) / 60).rounded())
        let meters = c.distanceDifferenceM

        let timeText =
            minutes == 0
            ? "Same time"
            : (minutes > 0
                ? "\(formatDuration(minutes)) slower"
                : "\(formatDuration(-minutes)) faster")

        // Mostrar en km si es 1000 m o más
        let absMeters = abs(meters)
        let distance =
            absMeters >= 1000
            ? "\(String(format: "%.1f", Double(absMeters) / 1000)) km"
            : "\(absMeters) m"
        let distanceText =
            meters == 0
            ? "same distance"
            : (meters > 0 ? "\(distance) longer" : "\(distance) shorter")

        return VStack(alignment: .leading, spacing: 4) {
            Text("Compared with route \(c.baselineRouteId)")
                .font(.caption).foregroundStyle(.secondary)
            Text("\(timeText) · \(distanceText)")
                .font(.subheadline).bold()
            Text(c.assessment)
                .font(.caption).foregroundStyle(.teal)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(10)
        .background(
            Color.blue.opacity(0.08),
            in: RoundedRectangle(cornerRadius: 12)
        )
    }

    // Convierte las coordenadas del JSON al formato del mapa
    func points(of route: Route) -> [CLLocationCoordinate2D] {
        route.coordinates.map {
            CLLocationCoordinate2D(
                latitude: $0.latitude,
                longitude: $0.longitude
            )
        }
    }

    // Centra el mapa en las rutas, dejándolas arriba de la tarjeta blanca
    func fitRoutes() {
        // Solo la ruta elegida
        let all =
            selectedRoute.map { points(of: $0) }
            ?? routes.flatMap { points(of: $0) }
        guard let minLat = all.map(\.latitude).min(),
            let maxLat = all.map(\.latitude).max(),
            let minLon = all.map(\.longitude).min(),
            let maxLon = all.map(\.longitude).max()
        else { return }

        let latSpan = (maxLat - minLat) * 1.8 + 0.004
        let lonSpan = (maxLon - minLon) * 1.3 + 0.004
        let center = CLLocationCoordinate2D(
            latitude: (minLat + maxLat) / 2 - latSpan * 0.15,
            longitude: (minLon + maxLon) / 2
        )
        withAnimation {
            position = .region(
                MKCoordinateRegion(
                    center: center,
                    span: MKCoordinateSpan(
                        latitudeDelta: latSpan,
                        longitudeDelta: lonSpan
                    )
                )
            )
        }
    }

    // Tarjeta con la información de la ruta elegida
    func detailCard(for route: Route) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Text(formatDuration(route.durationMinutes))
                    .lineLimit(1)
                    .minimumScaleFactor(0.7)
                    .font(.title).bold()
                if route.recommended {
                    Text("Recommended")
                        .font(.caption).bold()
                        .padding(.horizontal, 8)
                        .padding(.vertical, 4)
                        .background(Color.teal.opacity(0.15), in: Capsule())
                        .foregroundStyle(.teal)
                }
                Spacer()
            }

            Text(
                "\(String(format: "%.1f", route.distanceKm)) km · \(route.summary.replacingOccurrences(of: "Demo ", with: ""))"
            )
            .foregroundStyle(.secondary)

            HStack(spacing: 8) {
                infoTile(
                    icon: "snowflake",
                    title: "Snow",
                    value: route.meanStationSnowDepthCm.map { "\(Int($0)) cm" }
                        ?? "—"
                )
                infoTile(
                    icon: "exclamationmark.triangle",
                    title: "Ice risk",
                    value: route.iceRisk,
                    valueColor: route.iceRisk == "High" ? .red : .primary
                )
                infoTile(
                    icon: "truck.box",
                    title: "Removal",
                    value: removalText(route.removalSummary)
                )
            }

            if let c = currentComparison {
                comparisonRow(c)
            }
        }
    }

    // Un cuadrito con ícono, título y valor
    func infoTile(
        icon: String,
        title: String,
        value: String,
        valueColor: Color = .primary
    ) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Image(systemName: icon).foregroundStyle(.blue)
            Text(title).font(.caption).foregroundStyle(.secondary)
            Text(value).font(.subheadline).bold()
                .foregroundStyle(valueColor)
                .lineLimit(2)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(10)
        .background(Color(.systemGray6), in: RoundedRectangle(cornerRadius: 12))
    }
}

#Preview { ContentView() }
