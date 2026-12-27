# SolarConnect – Community Renewable Energy Awareness and Management Portal

## Project Overview

SolarConnect is a web-based platform designed to promote renewable energy awareness and support informed solar energy adoption. It provides users with tools to evaluate rooftop solar potential, analyse household energy consumption, track savings, participate in community initiatives and access solar-related information.

The application also includes an administrative dashboard for managing users, solar records, community initiatives and awareness content.

## Key Features

### User Modules
- **User Registration and Login:** Secure user authentication.
- **Solar Planner:** Estimate rooftop solar energy generation potential.
- **Energy Audit:** Analyse household electricity consumption.
- **Community Initiatives:** Explore and participate in renewable energy activities.
- **Savings Tracker:** Record and monitor solar energy savings.
- **Solar Awareness:** Access information about solar energy, government schemes, subsidies and installation partners.
- **AI Assistant:** Interact with an AI-powered assistant for solar-related queries.

### Admin Modules
- Admin registration and login.
- Dashboard with application statistics.
- Manage registered users.
- Manage solar calculations.
- Manage energy audit records.
- Manage community initiatives.
- Manage savings records.
- Add, edit and delete solar awareness content.

## Technologies Used

| Component | Technology |
|---|---|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python, Flask |
| Database | MySQL |
| AI Integration | Google Gemini API |
| Data Analysis | Python, Pandas |
| Visualisation | Matplotlib |
| Solar Radiation Data | NASA POWER |

## Dataset

The project uses solar radiation data for Bengaluru to support solar energy analysis and visualisation.

## Application Architecture

The application follows a client-server architecture:

- Frontend: Provides the user interface.
- Flask Backend: Handles application logic, routing and API requests.
- MySQL Database: Stores user accounts, calculations, audits, savings and community information.
- Gemini API: Supports the AI Assistant.

## Project Structure

```text
SolarConnect/
│
├── app.py
├── download_nasa_data.py
├── solarconnect_visualisation.py
├── dataset/
├── static/
│   └── css/
│       └── style.css
├── templates/
├── .gitignore
└── README.md
```

## Project Status

The core application modules have been implemented and tested locally.

## Developed As

M.Tech Software Engineering Project

**Project Name:** SolarConnect – Community Renewable Energy Awareness and Management Portal