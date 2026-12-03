//
//  RouteData.swift
//  SnowTracker1
//
//  Created by Alejandra Gonzalez on 2026-11-19.
//

import Foundation

// Lo que la app le manda al servidor (el "body" que pidió Hieu)
struct RouteRequest: Codable {
    let start: Coordinate
    let destination: Coordinate
}

// Respuesta completa del servidor (solo lo que la app usa)
struct RouteResponse: Codable {
    let routes: [Route]
    let comparisons: [Comparison]?
    let homeWeather: HomeWeather?
}

// Una ruta (A, B, C o D)
struct Route: Codable, Identifiable {
    let id: String
    let summary: String
    let durationMinutes: Int
    let distanceKm: Double
    let meanStationSnowDepthCm: Double?
    let iceRisk: String
    let removalSummary: String
    let nextPlannedRemovalAt: String?
    let recommended: Bool
    let coordinates: [Coordinate]
}

// Un punto del mapa
struct Coordinate: Codable {
    let latitude: Double
    let longitude: Double
}

// Comparación entre dos rutas (ya calculada por el servidor)
struct Comparison: Codable {
    let baselineRouteId: String
    let candidateRouteId: String
    let durationDifferenceSeconds: Int
    let distanceDifferenceM: Int
    let assessment: String
}

// Clima para la pantalla 1
struct HomeWeather: Codable {
    let currentTemperatureC: Double?
    let currentCondition: String?
    let snowfallSince6amCm: Double?
}

// Traduce el texto de Planif-Neige a algo claro para el usuario
func removalText(_ summary: String) -> String {
    switch summary {
    case "Loading done":     return "Done"
    case "Loading planned":  return "Planned"
    case "Loading underway": return "In progress"
    case "Not loaded":       return "Not scheduled"
    default:                 return summary
    }
}

//Convierte minutos a un texto facil de leer
func formatDuration(_ minutes: Int) -> String {
    let hours = minutes / 60
    let mins = minutes % 60
    if hours == 0 {
        return "\(mins) min"
    } else if mins == 0 {
        return "\(hours) h"
    } else {
        return "\(hours) h \(mins) min"
    }
}

// error message
struct ServerError: Codable {
    let detail: String
}
