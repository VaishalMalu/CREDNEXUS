export type IndiaLocationMap = Record<string, Record<string, string[]>>;

export const INDIA_LOCATIONS: IndiaLocationMap = {
  'Andhra Pradesh': {
    'Anantapur': ['Anantapur', 'Dharmavaram', 'Hindupur', 'Tadipatri'],
    'Chittoor': ['Chittoor', 'Madanapalle', 'Tirupati'],
    'East Godavari': ['Kakinada', 'Rajahmundry', 'Amalapuram'],
    'Guntur': ['Guntur', 'Tenali', 'Narasaraopet'],
    'Krishna': ['Vijayawada', 'Machilipatnam', 'Gudivada'],
    'Kurnool': ['Kurnool', 'Nandyal', 'Adoni'],
    'Nellore': ['Nellore', 'Gudur', 'Kavali'],
    'Visakhapatnam': ['Visakhapatnam', 'Anakapalle', 'Bheemunipatnam'],
  },
  'Arunachal Pradesh': {
    'Papum Pare': ['Itanagar', 'Naharlagun'],
    'Tawang': ['Tawang'],
    'Changlang': ['Changlang', 'Miao'],
  },
  'Assam': {
    'Kamrup Metropolitan': ['Guwahati', 'Dispur'],
    'Dibrugarh': ['Dibrugarh', 'Naharkatiya'],
    'Jorhat': ['Jorhat', 'Mariani'],
    'Cachar': ['Silchar', 'Lakhipur'],
    'Nagaon': ['Nagaon', 'Hojai'],
  },
  'Bihar': {
    'Patna': ['Patna', 'Danapur', 'Bihta'],
    'Gaya': ['Gaya', 'Bodh Gaya', 'Sherghati'],
    'Muzaffarpur': ['Muzaffarpur', 'Motipur'],
    'Bhagalpur': ['Bhagalpur', 'Sultanganj'],
    'Darbhanga': ['Darbhanga', 'Laheriasarai'],
  },
  'Chhattisgarh': {
    'Raipur': ['Raipur', 'Naya Raipur', 'Arang'],
    'Durg': ['Durg', 'Bhilai'],
    'Bilaspur': ['Bilaspur', 'Takhatpur'],
    'Korba': ['Korba', 'Katghora'],
  },
  'Delhi': {
    'Central Delhi': ['New Delhi', 'Connaught Place', 'Karol Bagh'],
    'East Delhi': ['Preet Vihar', 'Mayur Vihar', 'Laxmi Nagar'],
    'New Delhi': ['New Delhi', 'Chanakyapuri'],
    'North Delhi': ['Civil Lines', 'Rohini', 'Model Town'],
    'South Delhi': ['Saket', 'Hauz Khas', 'Okhla', 'Nehru Place'],
    'West Delhi': ['Janakpuri', 'Rajouri Garden', 'Dwarka'],
  },
  'Goa': {
    'North Goa': ['Panaji', 'Mapusa', 'Ponda'],
    'South Goa': ['Margao', 'Vasco da Gama', 'Mormugao'],
  },
  'Gujarat': {
    'Ahmedabad': ['Ahmedabad', 'Sanand', 'Dholka'],
    'Surat': ['Surat', 'Hazira', 'Bardoli'],
    'Vadodara': ['Vadodara', 'Savli', 'Padra'],
    'Rajkot': ['Rajkot', 'Gondal', 'Jetpur'],
    'Bhavnagar': ['Bhavnagar', 'Mahuva'],
    'Jamnagar': ['Jamnagar', 'Khambhalia'],
    'Kutch': ['Bhuj', 'Gandhidham', 'Mundra'],
  },
  'Haryana': {
    'Gurugram': ['Gurugram', 'Manesar', 'Sohna'],
    'Faridabad': ['Faridabad', 'Ballabgarh'],
    'Panipat': ['Panipat', 'Samalkha'],
    'Ambala': ['Ambala', 'Ambala Cantt'],
    'Hisar': ['Hisar', 'Hansi'],
    'Karnal': ['Karnal', 'Gharaunda'],
  },
  'Himachal Pradesh': {
    'Shimla': ['Shimla', 'Rampur'],
    'Solan': ['Solan', 'Baddi', 'Parwanoo'],
    'Kangra': ['Dharamshala', 'Kangra', 'Palampur'],
    'Mandi': ['Mandi', 'Sundernagar'],
  },
  'Jammu and Kashmir': {
    'Jammu': ['Jammu', 'Bari Brahmana'],
    'Srinagar': ['Srinagar', 'Hazratbal'],
    'Anantnag': ['Anantnag', 'Pahalgam'],
  },
  'Jharkhand': {
    'Ranchi': ['Ranchi', 'Tatisilwai'],
    'East Singhbhum': ['Jamshedpur', 'Ghatshila'],
    'Dhanbad': ['Dhanbad', 'Jharia', 'Sindri'],
    'Bokaro': ['Bokaro Steel City', 'Chas'],
  },
  'Karnataka': {
    'Bengaluru Urban': ['Bengaluru', 'Electronic City', 'Yelahanka', 'Peenya'],
    'Bengaluru Rural': ['Devanahalli', 'Doddaballapura', 'Hoskote'],
    'Mysuru': ['Mysuru', 'Nanjangud'],
    'Dakshina Kannada': ['Mangaluru', 'Bantwal', 'Puttur'],
    'Belagavi': ['Belagavi', 'Gokak', 'Nipani'],
    'Dharwad': ['Hubballi', 'Dharwad'],
    'Kalaburagi': ['Kalaburagi', 'Sedam'],
    'Tumakuru': ['Tumakuru', 'Tiptur'],
  },
  'Kerala': {
    'Ernakulam': ['Kochi', 'Aluva', 'Kakkanad', 'Perumbavoor'],
    'Thiruvananthapuram': ['Thiruvananthapuram', 'Neyyattinkara', 'Attingal'],
    'Kozhikode': ['Kozhikode', 'Vadakara'],
    'Thrissur': ['Thrissur', 'Chalakudy', 'Irinjalakuda'],
    'Kollam': ['Kollam', 'Karunagappally'],
    'Palakkad': ['Palakkad', 'Ottapalam'],
  },
  'Madhya Pradesh': {
    'Indore': ['Indore', 'Pithampur', 'Mhow'],
    'Bhopal': ['Bhopal', 'Mandideep'],
    'Jabalpur': ['Jabalpur', 'Sihora'],
    'Gwalior': ['Gwalior', 'Dabra'],
    'Ujjain': ['Ujjain', 'Nagda'],
  },
  'Maharashtra': {
    'Mumbai City': ['Mumbai', 'Nariman Point', 'Lower Parel'],
    'Mumbai Suburban': ['Andheri', 'Bandra', 'Borivali', 'Kurla'],
    'Pune': ['Pune', 'Pimpri-Chinchwad', 'Chakan', 'Hinjewadi'],
    'Thane': ['Thane', 'Navi Mumbai', 'Kalyan', 'Bhiwandi'],
    'Nagpur': ['Nagpur', 'Hingna', 'Kamptee'],
    'Nashik': ['Nashik', 'Malegaon', 'Sinnar'],
    'Chhatrapati Sambhajinagar': ['Aurangabad', 'Waluj'],
    'Kolhapur': ['Kolhapur', 'Ichalkaranji'],
  },
  'Manipur': {
    'Imphal West': ['Imphal'],
    'Imphal East': ['Porompat'],
  },
  'Meghalaya': {
    'East Khasi Hills': ['Shillong', 'Cherrapunji'],
    'Ri-Bhoi': ['Nongpoh'],
  },
  'Mizoram': {
    'Aizawl': ['Aizawl'],
    'Lunglei': ['Lunglei'],
  },
  'Nagaland': {
    'Dimapur': ['Dimapur'],
    'Kohima': ['Kohima'],
  },
  'Odisha': {
    'Khordha': ['Bhubaneswar', 'Khordha', 'Jatni'],
    'Cuttack': ['Cuttack', 'Choudwar'],
    'Sundargarh': ['Rourkela', 'Sundargarh'],
    'Ganjam': ['Berhampur', 'Chhatrapur'],
    'Sambalpur': ['Sambalpur', 'Burla'],
  },
  'Puducherry': {
    'Puducherry': ['Puducherry', 'Oulgaret', 'Villianur', 'Ariyankuppam'],
    'Karaikal': ['Karaikal', 'Thirunallar'],
    'Mahe': ['Mahe'],
    'Yanam': ['Yanam'],
  },
  'Punjab': {
    'Ludhiana': ['Ludhiana', 'Khanna', 'Jagraon'],
    'Amritsar': ['Amritsar', 'Ajnala'],
    'Jalandhar': ['Jalandhar', 'Phagwara'],
    'SAS Nagar': ['Mohali', 'Zirakpur', 'Kharar'],
    'Patiala': ['Patiala', 'Rajpura'],
  },
  'Rajasthan': {
    'Jaipur': ['Jaipur', 'Sitapura', 'Bagru'],
    'Jodhpur': ['Jodhpur', 'Pali'],
    'Udaipur': ['Udaipur', 'Rajsamand'],
    'Kota': ['Kota', 'Ramganj Mandi'],
    'Alwar': ['Alwar', 'Bhiwadi', 'Neemrana'],
    'Ajmer': ['Ajmer', 'Kishangarh'],
  },
  'Sikkim': {
    'Gangtok': ['Gangtok', 'Singtam'],
    'Namchi': ['Namchi'],
  },
  'Tamil Nadu': {
    'Chennai': ['Chennai', 'Guindy', 'Ambattur', 'Adyar', 'Tambaram'],
    'Coimbatore': ['Coimbatore', 'Pollachi', 'Mettupalayam'],
    'Madurai': ['Madurai', 'Thirumangalam', 'Melur'],
    'Tiruchirappalli': ['Tiruchirappalli', 'Srirangam', 'Manapparai'],
    'Salem': ['Salem', 'Mettur', 'Attur'],
    'Tiruppur': ['Tiruppur', 'Avinashi', 'Udumalaipettai'],
    'Erode': ['Erode', 'Gobichettipalayam', 'Bhavani'],
    'Vellore': ['Vellore', 'Katpadi', 'Gudiyatham'],
    'Cuddalore': ['Cuddalore', 'Chidambaram', 'Neyveli'],
    'Villupuram': ['Villupuram', 'Tindivanam'],
    'Kancheepuram': ['Kancheepuram', 'Sriperumbudur'],
    'Chengalpattu': ['Chengalpattu', 'Maraimalai Nagar', 'Mahabalipuram'],
    'Hosur / Krishnagiri': ['Hosur', 'Krishnagiri'],
    'Tirunelveli': ['Tirunelveli', 'Palayamkottai'],
    'Thoothukudi': ['Thoothukudi', 'Kovilpatti'],
    'Thanjavur': ['Thanjavur', 'Kumbakonam'],
  },
  'Telangana': {
    'Hyderabad': ['Hyderabad', 'Secunderabad', 'Banjara Hills'],
    'Rangareddy': ['Shamshabad', 'Gachibowli', 'LB Nagar'],
    'Medchal-Malkajgiri': ['Kukatpally', 'Uppal', 'Jeedimetla'],
    'Warangal': ['Warangal', 'Hanamkonda'],
    'Nizamabad': ['Nizamabad', 'Bodhan'],
    'Karimnagar': ['Karimnagar', 'Ramagundam'],
  },
  'Tripura': {
    'West Tripura': ['Agartala'],
    'Gomati': ['Udaipur'],
  },
  'Uttar Pradesh': {
    'Gautam Buddha Nagar': ['Noida', 'Greater Noida', 'Dadri'],
    'Ghaziabad': ['Ghaziabad', 'Sahibabad', 'Modinagar'],
    'Lucknow': ['Lucknow', 'Chinhat'],
    'Kanpur Nagar': ['Kanpur', 'Unnao'],
    'Agra': ['Agra', 'Firozabad'],
    'Varanasi': ['Varanasi', 'Mughalsarai'],
    'Meerut': ['Meerut', 'Hapur'],
    'Prayagraj': ['Prayagraj', 'Naini'],
  },
  'Uttarakhand': {
    'Dehradun': ['Dehradun', 'Rishikesh', 'Vikasnagar'],
    'Haridwar': ['Haridwar', 'Roorkee'],
    'Udham Singh Nagar': ['Rudrapur', 'Kashipur', 'Pantnagar'],
    'Nainital': ['Haldwani', 'Nainital'],
  },
  'West Bengal': {
    'Kolkata': ['Kolkata', 'Salt Lake', 'New Town'],
    'Howrah': ['Howrah', 'Uluberia'],
    'North 24 Parganas': ['Barasat', 'Barrackpore', 'Rajarhat'],
    'Paschim Bardhaman': ['Durgapur', 'Asansol'],
    'Darjeeling': ['Siliguri', 'Darjeeling'],
  },
  'Chandigarh': {
    'Chandigarh': ['Chandigarh', 'Manimajra'],
  },
};

export const ALL_STATES: string[] = Object.keys(INDIA_LOCATIONS).sort();

export function getDistrictsForState(state: string): string[] {
  if (state && INDIA_LOCATIONS[state]) {
    return Object.keys(INDIA_LOCATIONS[state]).sort();
  }
  const all = new Set<string>();
  for (const districts of Object.values(INDIA_LOCATIONS)) {
    for (const district of Object.keys(districts)) {
      all.add(district);
    }
  }
  return Array.from(all).sort();
}

export function getCitiesForSelection(state: string, district: string): string[] {
  if (state && district && INDIA_LOCATIONS[state]?.[district]) {
    return [...INDIA_LOCATIONS[state][district]].sort();
  }
  if (district) {
    for (const districts of Object.values(INDIA_LOCATIONS)) {
      if (districts[district]) {
        return [...districts[district]].sort();
      }
    }
  }
  if (state && INDIA_LOCATIONS[state]) {
    const all = new Set<string>();
    for (const cities of Object.values(INDIA_LOCATIONS[state])) {
      for (const city of cities) {
        all.add(city);
      }
    }
    return Array.from(all).sort();
  }
  const all = new Set<string>();
  for (const districts of Object.values(INDIA_LOCATIONS)) {
    for (const cities of Object.values(districts)) {
      for (const city of cities) {
        all.add(city);
      }
    }
  }
  return Array.from(all).sort();
}

export function findLocationByDistrict(district: string): { state: string; district: string } | null {
  for (const [state, districts] of Object.entries(INDIA_LOCATIONS)) {
    if (districts[district]) {
      return { state, district };
    }
  }
  return null;
}

export function findLocationByCity(city: string, preferredState?: string, preferredDistrict?: string): { state: string; district: string; city: string } | null {
  if (preferredState && preferredDistrict && INDIA_LOCATIONS[preferredState]?.[preferredDistrict]?.includes(city)) {
    return { state: preferredState, district: preferredDistrict, city };
  }
  if (preferredState && INDIA_LOCATIONS[preferredState]) {
    for (const [district, cities] of Object.entries(INDIA_LOCATIONS[preferredState])) {
      if (cities.includes(city)) {
        return { state: preferredState, district, city };
      }
    }
  }
  for (const [state, districts] of Object.entries(INDIA_LOCATIONS)) {
    for (const [district, cities] of Object.entries(districts)) {
      if (cities.includes(city)) {
        return { state, district, city };
      }
    }
  }
  return null;
}
