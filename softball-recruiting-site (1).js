// Backend - Node.js/Express Server (server.js)
const express = require('express');
const cors = require('cors');
const axios = require('axios');
const { Client } = require('twitter-api-sdk');
const mongoose = require('mongoose');
require('dotenv').config();

const app = express();
app.use(cors());
app.use(express.json());

// MongoDB connection
mongoose.connect(process.env.MONGODB_URI || 'mongodb://localhost:27017/softball-recruiting');

// Player Schema
const playerSchema = new mongoose.Schema({
  name: String,
  position: String,
  graduationYear: Number,
  highSchool: String,
  city: String,
  state: String,
  stats: {
    battingAverage: Number,
    era: Number,
    fieldsPlayed: [String]
  },
  social: {
    xUsername: String,
    xProfileData: Object,
    lastUpdated: Date
  },
  videos: [String],
  achievements: [String],
  contactEmail: String,
  phoneNumber: String,
  createdAt: { type: Date, default: Date.now }
});

const Player = mongoose.model('Player', playerSchema);

// Initialize X API client
const xClient = new Client(process.env.X_BEARER_TOKEN);

// Routes
// Get X user profile data
app.get('/api/x-profile/:username', async (req, res) => {
  try {
    const { username } = req.params;
    
    // Get user by username
    const user = await xClient.users.findUserByUsername(username, {
      'user.fields': ['profile_image_url', 'description', 'public_metrics', 'verified']
    });
    
    // Get recent tweets
    const tweets = await xClient.tweets.usersIdTweets(user.data.id, {
      max_results: 10,
      'tweet.fields': ['created_at', 'public_metrics']
    });
    
    res.json({
      profile: user.data,
      tweets: tweets.data
    });
  } catch (error) {
    console.error('X API Error:', error);
    res.status(500).json({ error: 'Failed to fetch X profile' });
  }
});

// Create/Update player profile
app.post('/api/players', async (req, res) => {
  try {
    const playerData = req.body;
    
    // If X username provided, fetch latest data
    if (playerData.social?.xUsername) {
      try {
        const xData = await xClient.users.findUserByUsername(playerData.social.xUsername, {
          'user.fields': ['profile_image_url', 'description', 'public_metrics']
        });
        
        playerData.social.xProfileData = xData.data;
        playerData.social.lastUpdated = new Date();
      } catch (xError) {
        console.error('X fetch error:', xError);
      }
    }
    
    const player = new Player(playerData);
    await player.save();
    res.json(player);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

// Get all players
app.get('/api/players', async (req, res) => {
  try {
    const { position, graduationYear, state } = req.query;
    const filter = {};
    
    if (position) filter.position = position;
    if (graduationYear) filter.graduationYear = parseInt(graduationYear);
    if (state) filter.state = state;
    
    const players = await Player.find(filter);
    res.json(players);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

// Get single player
app.get('/api/players/:id', async (req, res) => {
  try {
    const player = await Player.findById(req.params.id);
    if (!player) return res.status(404).json({ error: 'Player not found' });
    
    // Update X data if older than 24 hours
    if (player.social?.xUsername && 
        (!player.social.lastUpdated || 
         new Date() - player.social.lastUpdated > 24 * 60 * 60 * 1000)) {
      try {
        const xData = await xClient.users.findUserByUsername(player.social.xUsername, {
          'user.fields': ['profile_image_url', 'description', 'public_metrics']
        });
        
        player.social.xProfileData = xData.data;
        player.social.lastUpdated = new Date();
        await player.save();
      } catch (xError) {
        console.error('X update error:', xError);
      }
    }
    
    res.json(player);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

const PORT = process.env.PORT || 5000;
app.listen(PORT, () => {
  console.log(`Server running on port ${PORT}`);
});

// Frontend - React Components (App.js)
import React, { useState, useEffect } from 'react';
import axios from 'axios';
import './App.css';

const API_URL = process.env.REACT_APP_API_URL || 'http://localhost:5000/api';

function App() {
  const [players, setPlayers] = useState([]);
  const [selectedPlayer, setSelectedPlayer] = useState(null);
  const [filters, setFilters] = useState({
    position: '',
    graduationYear: '',
    state: ''
  });

  useEffect(() => {
    fetchPlayers();
  }, [filters]);

  const fetchPlayers = async () => {
    try {
      const params = new URLSearchParams(filters);
      const response = await axios.get(`${API_URL}/players?${params}`);
      setPlayers(response.data);
    } catch (error) {
      console.error('Error fetching players:', error);
    }
  };

  return (
    <div className="app">
      <header className="header">
        <h1>Softball Recruiting Network</h1>
        <nav>
          <a href="#players">Players</a>
          <a href="#add">Add Profile</a>
          <a href="#about">About</a>
        </nav>
      </header>

      <div className="filters">
        <select 
          value={filters.position} 
          onChange={(e) => setFilters({...filters, position: e.target.value})}
        >
          <option value="">All Positions</option>
          <option value="Pitcher">Pitcher</option>
          <option value="Catcher">Catcher</option>
          <option value="Infielder">Infielder</option>
          <option value="Outfielder">Outfielder</option>
        </select>

        <select 
          value={filters.graduationYear} 
          onChange={(e) => setFilters({...filters, graduationYear: e.target.value})}
        >
          <option value="">All Years</option>
          <option value="2024">2024</option>
          <option value="2025">2025</option>
          <option value="2026">2026</option>
          <option value="2027">2027</option>
        </select>

        <input
          type="text"
          placeholder="State (e.g., CA)"
          value={filters.state}
          onChange={(e) => setFilters({...filters, state: e.target.value})}
        />
      </div>

      <div className="players-grid">
        {players.map(player => (
          <PlayerCard 
            key={player._id} 
            player={player} 
            onClick={() => setSelectedPlayer(player)}
          />
        ))}
      </div>

      {selectedPlayer && (
        <PlayerModal 
          player={selectedPlayer} 
          onClose={() => setSelectedPlayer(null)}
        />
      )}

      <AddPlayerForm onPlayerAdded={fetchPlayers} />
    </div>
  );
}

function PlayerCard({ player, onClick }) {
  return (
    <div className="player-card" onClick={onClick}>
      {player.social?.xProfileData?.profile_image_url && (
        <img 
          src={player.social.xProfileData.profile_image_url} 
          alt={player.name}
          className="player-avatar"
        />
      )}
      <h3>{player.name}</h3>
      <p>{player.position} • Class of {player.graduationYear}</p>
      <p>{player.city}, {player.state}</p>
      {player.stats?.battingAverage && (
        <p>BA: {player.stats.battingAverage}</p>
      )}
    </div>
  );
}

function PlayerModal({ player, onClose }) {
  const [xProfile, setXProfile] = useState(null);

  useEffect(() => {
    if (player.social?.xUsername) {
      fetchXProfile(player.social.xUsername);
    }
  }, [player]);

  const fetchXProfile = async (username) => {
    try {
      const response = await axios.get(`${API_URL}/x-profile/${username}`);
      setXProfile(response.data);
    } catch (error) {
      console.error('Error fetching X profile:', error);
    }
  };

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal-content" onClick={(e) => e.stopPropagation()}>
        <button className="close-btn" onClick={onClose}>×</button>
        
        <div className="player-details">
          <h2>{player.name}</h2>
          <p>{player.position} • {player.highSchool}</p>
          <p>{player.city}, {player.state} • Class of {player.graduationYear}</p>
          
          {player.stats && (
            <div className="stats">
              <h3>Stats</h3>
              {player.stats.battingAverage && <p>Batting Average: {player.stats.battingAverage}</p>}
              {player.stats.era && <p>ERA: {player.stats.era}</p>}
            </div>
          )}

          {player.achievements?.length > 0 && (
            <div className="achievements">
              <h3>Achievements</h3>
              <ul>
                {player.achievements.map((achievement, i) => (
                  <li key={i}>{achievement}</li>
                ))}
              </ul>
            </div>
          )}

          {xProfile && (
            <div className="social-section">
              <h3>X Profile</h3>
              <div className="x-profile">
                <img src={xProfile.profile.profile_image_url} alt="" />
                <div>
                  <p>@{xProfile.profile.username}</p>
                  <p>{xProfile.profile.description}</p>
                  <p>Followers: {xProfile.profile.public_metrics.followers_count}</p>
                </div>
              </div>
              
              {xProfile.tweets && (
                <div className="recent-tweets">
                  <h4>Recent Posts</h4>
                  {xProfile.tweets.slice(0, 3).map(tweet => (
                    <div key={tweet.id} className="tweet">
                      <p>{tweet.text}</p>
                      <small>{new Date(tweet.created_at).toLocaleDateString()}</small>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          <div className="contact">
            <h3>Contact</h3>
            <p>Email: {player.contactEmail}</p>
            {player.phoneNumber && <p>Phone: {player.phoneNumber}</p>}
          </div>
        </div>
      </div>
    </div>
  );
}

function AddPlayerForm({ onPlayerAdded }) {
  const [formData, setFormData] = useState({
    name: '',
    position: '',
    graduationYear: '',
    highSchool: '',
    city: '',
    state: '',
    stats: {
      battingAverage: '',
      era: ''
    },
    social: {
      xUsername: ''
    },
    achievements: [''],
    contactEmail: '',
    phoneNumber: ''
  });

  const handleSubmit = async (e) => {
    e.preventDefault();
    try {
      await axios.post(`${API_URL}/players`, formData);
      alert('Player profile created successfully!');
      onPlayerAdded();
      // Reset form
      setFormData({
        name: '',
        position: '',
        graduationYear: '',
        highSchool: '',
        city: '',
        state: '',
        stats: { battingAverage: '', era: '' },
        social: { xUsername: '' },
        achievements: [''],
        contactEmail: '',
        phoneNumber: ''
      });
    } catch (error) {
      alert('Error creating profile: ' + error.message);
    }
  };

  return (
    <form className="add-player-form" onSubmit={handleSubmit}>
      <h2>Add Player Profile</h2>
      
      <input
        type="text"
        placeholder="Player Name"
        value={formData.name}
        onChange={(e) => setFormData({...formData, name: e.target.value})}
        required
      />

      <select
        value={formData.position}
        onChange={(e) => setFormData({...formData, position: e.target.value})}
        required
      >
        <option value="">Select Position</option>
        <option value="Pitcher">Pitcher</option>
        <option value="Catcher">Catcher</option>
        <option value="Infielder">Infielder</option>
        <option value="Outfielder">Outfielder</option>
      </select>

      <input
        type="number"
        placeholder="Graduation Year"
        value={formData.graduationYear}
        onChange={(e) => setFormData({...formData, graduationYear: e.target.value})}
        required
      />

      <input
        type="text"
        placeholder="High School"
        value={formData.highSchool}
        onChange={(e) => setFormData({...formData, highSchool: e.target.value})}
        required
      />

      <input
        type="text"
        placeholder="City"
        value={formData.city}
        onChange={(e) => setFormData({...formData, city: e.target.value})}
        required
      />

      <input
        type="text"
        placeholder="State (e.g., CA)"
        value={formData.state}
        onChange={(e) => setFormData({...formData, state: e.target.value})}
        required
      />

      <input
        type="number"
        step="0.001"
        placeholder="Batting Average"
        value={formData.stats.battingAverage}
        onChange={(e) => setFormData({
          ...formData, 
          stats: {...formData.stats, battingAverage: e.target.value}
        })}
      />

      <input
        type="text"
        placeholder="X Username (without @)"
        value={formData.social.xUsername}
        onChange={(e) => setFormData({
          ...formData,
          social: {...formData.social, xUsername: e.target.value}
        })}
      />

      <input
        type="email"
        placeholder="Contact Email"
        value={formData.contactEmail}
        onChange={(e) => setFormData({...formData, contactEmail: e.target.value})}
        required
      />

      <button type="submit">Create Profile</button>
    </form>
  );
}

export default App;

// CSS Styles (App.css)
.app {
  min-height: 100vh;
  background: #f5f5f5;
}

.header {
  background: #2c3e50;
  color: white;
  padding: 1rem 2rem;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.header h1 {
  margin: 0;
  font-size: 2rem;
}

.header nav a {
  color: white;
  text-decoration: none;
  margin-left: 2rem;
}

.filters {
  padding: 2rem;
  background: white;
  display: flex;
  gap: 1rem;
  box-shadow: 0 2px 4px rgba(0,0,0,0.1);
}

.filters select, .filters input {
  padding: 0.5rem;
  border: 1px solid #ddd;
  border-radius: 4px;
}

.players-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 2rem;
  padding: 2rem;
}

.player-card {
  background: white;
  border-radius: 8px;
  padding: 1.5rem;
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
  cursor: pointer;
  transition: transform 0.2s;
}

.player-card:hover {
  transform: translateY(-4px);
  box-shadow: 0 4px 12px rgba(0,0,0,0.15);
}

.player-avatar {
  width: 60px;
  height: 60px;
  border-radius: 50%;
  margin-bottom: 1rem;
}

.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0,0,0,0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
}

.modal-content {
  background: white;
  border-radius: 8px;
  padding: 2rem;
  max-width: 600px;
  max-height: 90vh;
  overflow-y: auto;
  position: relative;
}

.close-btn {
  position: absolute;
  top: 1rem;
  right: 1rem;
  background: none;
  border: none;
  font-size: 2rem;
  cursor: pointer;
}

.x-profile {
  display: flex;
  gap: 1rem;
  align-items: center;
  margin: 1rem 0;
  padding: 1rem;
  background: #f5f5f5;
  border-radius: 8px;
}

.x-profile img {
  width: 50px;
  height: 50px;
  border-radius: 50%;
}

.tweet {
  padding: 0.5rem;
  margin: 0.5rem 0;
  background: #f9f9f9;
  border-radius: 4px;
}

.add-player-form {
  max-width: 500px;
  margin: 2rem auto;
  background: white;
  padding: 2rem;
  border-radius: 8px;
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
}

.add-player-form input,
.add-player-form select {
  width: 100%;
  padding: 0.5rem;
  margin: 0.5rem 0;
  border: 1px solid #ddd;
  border-radius: 4px;
}

.add-player-form button {
  width: 100%;
  padding: 0.75rem;
  background: #3498db;
  color: white;
  border: none;
  border-radius: 4px;
  font-size: 1rem;
  cursor: pointer;
}

.add-player-form button:hover {
  background: #2980b9;
}

// Package.json (Backend)
{
  "name": "softball-recruiting-backend",
  "version": "1.0.0",
  "main": "server.js",
  "scripts": {
    "start": "node server.js",
    "dev": "nodemon server.js"
  },
  "dependencies": {
    "express": "^4.18.2",
    "cors": "^2.8.5",
    "axios": "^1.6.0",
    "twitter-api-sdk": "^1.2.1",
    "mongoose": "^7.6.0",
    "dotenv": "^16.3.1"
  },
  "devDependencies": {
    "nodemon": "^3.0.1"
  }
}

// Package.json (Frontend)
{
  "name": "softball-recruiting-frontend",
  "version": "1.0.0",
  "dependencies": {
    "react": "^18.2.0",
    "react-dom": "^18.2.0",
    "axios": "^1.6.0"
  },
  "scripts": {
    "start": "react-scripts start",
    "build": "react-scripts build",
    "test": "react-scripts test",
    "eject": "react-scripts eject"
  }
}

// .env file (Backend)
X_BEARER_TOKEN=your_x_bearer_token_here
MONGODB_URI=mongodb://localhost:27017/softball-recruiting
PORT=5000

// Setup Instructions:
// 1. Set up X API access:
//    - Apply for X API access at developer.twitter.com
//    - Create a project and app
//    - Get your Bearer Token
//
// 2. Install MongoDB locally or use MongoDB Atlas
//
// 3. Backend setup:
//    cd backend
//    npm install
//    Create .env file with your credentials
//    npm run dev
//
// 4. Frontend setup:
//    cd frontend
//    npx create-react-app . --template minimal
//    npm install axios
//    Replace App.js and App.css with the code above
//    npm start
//
// 5. Features included:
//    - Player profile creation with X integration
//    - Automatic X profile data fetching
//    - Search and filter functionality
//    - Player detail views with recent tweets
//    - Responsive design
//    - MongoDB data persistence