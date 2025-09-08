import React, { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import { Button } from './components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from './components/ui/card';
import { Textarea } from './components/ui/textarea';
import { Badge } from './components/ui/badge';
import { Alert, AlertDescription } from './components/ui/alert';
import { Toaster } from './components/ui/toaster';
import { useToast } from './hooks/use-toast';
import { CheckCircle, AlertCircle, Play, Square, Camera, Brain, Timer } from 'lucide-react';
import './App.css';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

function App() {
  const [text, setText] = useState('');
  const [isActive, setIsActive] = useState(false);
  const [sessionId, setSessionId] = useState(null);
  const [grammarResults, setGrammarResults] = useState([]);
  const [isChecking, setIsChecking] = useState(false);
  const [sessionStats, setSessionStats] = useState({ error_count: 0, checks_performed: 0 });
  const { toast } = useToast();
  const checkTimeoutRef = useRef(null);

  // Real-time grammar checking
  useEffect(() => {
    if (isActive && sessionId && text.trim().length > 10) {
      // Clear previous timeout
      if (checkTimeoutRef.current) {
        clearTimeout(checkTimeoutRef.current);
      }
      
      // Set new timeout for debounced checking
      checkTimeoutRef.current = setTimeout(() => {
        performGrammarCheck();
      }, 2000); // Check after 2 seconds of no typing
    }
    
    return () => {
      if (checkTimeoutRef.current) {
        clearTimeout(checkTimeoutRef.current);
      }
    };
  }, [text, isActive, sessionId]);

  // Poll session status
  useEffect(() => {
    let statusInterval;
    if (isActive && sessionId) {
      statusInterval = setInterval(async () => {
        try {
          const response = await axios.get(`${API}/grammar/session/${sessionId}/status`);
          setSessionStats({
            error_count: response.data.error_count,
            checks_performed: response.data.checks_performed
          });
        } catch (error) {
          console.error('Status update failed:', error);
        }
      }, 5000);
    }
    
    return () => {
      if (statusInterval) {
        clearInterval(statusInterval);
      }
    };
  }, [isActive, sessionId]);

  const startSession = async () => {
    try {
      setIsChecking(true);
      const response = await axios.post(`${API}/grammar/start-session`);
      setSessionId(response.data.session_id);
      setIsActive(true);
      setGrammarResults([]);
      setSessionStats({ error_count: 0, checks_performed: 0 });
      
      toast({
        title: "Grammar Guard Started",
        description: "Now monitoring your text for grammar mistakes!",
        duration: 3000,
      });
    } catch (error) {
      console.error('Failed to start session:', error);
      toast({
        title: "Error",
        description: "Failed to start grammar checking session",
        variant: "destructive",
      });
    } finally {
      setIsChecking(false);
    }
  };

  const stopSession = async () => {
    if (!sessionId) return;
    
    try {
      await axios.post(`${API}/grammar/stop-session/${sessionId}`);
      setIsActive(false);
      setSessionId(null);
      
      toast({
        title: "Grammar Guard Stopped",
        description: "Session ended successfully",
        duration: 3000,
      });
    } catch (error) {
      console.error('Failed to stop session:', error);
      toast({
        title: "Error",
        description: "Failed to stop session",
        variant: "destructive",
      });
    }
  };

  const performGrammarCheck = async () => {
    if (!sessionId || !text.trim()) return;
    
    try {
      setIsChecking(true);
      const response = await axios.post(`${API}/grammar/check`, {
        text: text,
        session_id: sessionId
      });
      
      const result = response.data;
      
      // Add to results with timestamp
      setGrammarResults(prev => [
        { ...result, id: Date.now() },
        ...prev.slice(0, 4) // Keep only last 5 results
      ]);
      
      // Show notification if errors found
      if (result.has_errors) {
        toast({
          title: "Grammar Issues Found!",
          description: `Found ${result.errors.length} grammar mistakes. Screenshot taken.`,
          duration: 4000,
        });
      }
      
    } catch (error) {
      console.error('Grammar check failed:', error);
      toast({
        title: "Check Failed",
        description: "Unable to check grammar at this time",
        variant: "destructive",
      });
    } finally {
      setIsChecking(false);
    }
  };

  const formatTimestamp = (timestamp) => {
    return new Date(timestamp).toLocaleTimeString();
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-indigo-50 via-white to-purple-50">
      <div className="container mx-auto px-4 py-8">
        {/* Header */}
        <div className="text-center mb-8">
          <div className="flex items-center justify-center gap-3 mb-4">
            <div className="p-3 bg-gradient-to-r from-indigo-500 to-purple-600 rounded-full">
              <Brain className="w-8 h-8 text-white" />
            </div>
            <h1 className="text-4xl font-bold bg-gradient-to-r from-indigo-600 to-purple-600 bg-clip-text text-transparent">
              Grammar Guard
            </h1>
          </div>
          <p className="text-gray-600 text-lg">
            AI-powered real-time grammar checking with visual error detection
          </p>
        </div>

        {/* Control Panel */}
        <Card className="mb-6 bg-white/70 backdrop-blur-sm border-0 shadow-lg">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Timer className="w-5 h-5" />
              Grammar Monitoring Controls
            </CardTitle>
            <CardDescription>
              Start monitoring to detect grammar mistakes in real-time
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="flex items-center gap-4 mb-4">
              <Button 
                onClick={startSession} 
                disabled={isActive || isChecking}
                className="bg-gradient-to-r from-green-500 to-green-600 hover:from-green-600 hover:to-green-700 text-white px-6 py-2 rounded-lg font-medium transition-all duration-200 shadow-md hover:shadow-lg"
              >
                <Play className="w-4 h-4 mr-2" />
                Start Monitoring
              </Button>
              
              <Button 
                onClick={stopSession} 
                disabled={!isActive}
                variant="outline"
                className="border-red-300 text-red-600 hover:bg-red-50 px-6 py-2 rounded-lg font-medium transition-all duration-200"
              >
                <Square className="w-4 h-4 mr-2" />
                Stop
              </Button>
              
              <div className="flex items-center gap-2">
                <div className={`w-3 h-3 rounded-full ${isActive ? 'bg-green-500 pulse' : 'bg-gray-300'}`}></div>
                <span className="text-sm font-medium">
                  {isActive ? 'Active' : 'Inactive'}
                </span>
              </div>
            </div>
            
            {isActive && (
              <div className="flex gap-4 text-sm text-gray-600">
                <Badge variant="secondary" className="bg-blue-100 text-blue-700">
                  Errors Found: {sessionStats.error_count}
                </Badge>
                <Badge variant="secondary" className="bg-purple-100 text-purple-700">
                  Checks: {sessionStats.checks_performed}
                </Badge>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Text Input Area */}
        <Card className="mb-6 bg-white/70 backdrop-blur-sm border-0 shadow-lg">
          <CardHeader>
            <CardTitle>Text Input</CardTitle>
            <CardDescription>
              Type your text below. Grammar checking will start automatically after 2 seconds of inactivity.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Start typing your text here... Grammar checking will begin automatically when monitoring is active."
              className="min-h-[200px] text-base leading-relaxed resize-none border-2 border-gray-200 focus:border-indigo-400 transition-all duration-200"
              disabled={!isActive}
            />
            
            {isChecking && (
              <div className="mt-3 flex items-center gap-2 text-indigo-600">
                <div className="animate-spin rounded-full h-4 w-4 border-2 border-indigo-600 border-t-transparent"></div>
                <span className="text-sm">Checking grammar...</span>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Results Section */}
        {grammarResults.length > 0 && (
          <Card className="bg-white/70 backdrop-blur-sm border-0 shadow-lg">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Camera className="w-5 h-5" />
                Grammar Check Results
              </CardTitle>
              <CardDescription>
                Recent grammar analysis with visual screenshots
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="space-y-4">
                {grammarResults.map((result, index) => (
                  <div key={result.id} className="border border-gray-200 rounded-lg p-4 bg-white/50">
                    <div className="flex items-center justify-between mb-3">
                      <div className="flex items-center gap-2">
                        {result.has_errors ? (
                          <AlertCircle className="w-5 h-5 text-red-500" />
                        ) : (
                          <CheckCircle className="w-5 h-5 text-green-500" />
                        )}
                        <span className="font-medium">
                          {result.has_errors ? 'Issues Found' : 'No Issues'}
                        </span>
                        <Badge variant={result.has_errors ? 'destructive' : 'secondary'}>
                          {result.errors.length} errors
                        </Badge>
                      </div>
                      <span className="text-sm text-gray-500">
                        {formatTimestamp(result.timestamp)}
                      </span>
                    </div>

                    {/* Error Details */}
                    {result.has_errors && result.errors.length > 0 && (
                      <div className="mb-4">
                        <h4 className="font-medium mb-2 text-gray-700">Detected Issues:</h4>
                        <div className="space-y-2">
                          {result.errors.map((error, errorIndex) => (
                            <Alert key={errorIndex} className="border-orange-200 bg-orange-50">
                              <AlertDescription>
                                <div className="flex flex-col gap-1">
                                  <div className="flex items-center gap-2">
                                    <Badge variant="outline" className="text-xs">
                                      {error.type}
                                    </Badge>
                                    <span className="font-medium text-red-700">
                                      "{error.text}"
                                    </span>
                                    <span className="text-gray-600">→</span>
                                    <span className="font-medium text-green-700">
                                      "{error.correction}"
                                    </span>
                                  </div>
                                  <p className="text-sm text-gray-600">
                                    {error.explanation}
                                  </p>
                                </div>
                              </AlertDescription>
                            </Alert>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Screenshot */}
                    {result.screenshot_base64 && (
                      <div className="mt-4">
                        <h4 className="font-medium mb-2 text-gray-700">Screenshot with Error Markers:</h4>
                        <div className="border-2 border-gray-200 rounded-lg p-2 bg-gray-50">
                          <img
                            src={`data:image/jpeg;base64,${result.screenshot_base64}`}
                            alt="Grammar check screenshot"
                            className="w-full h-auto rounded border shadow-sm"
                          />
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        )}
      </div>
      <Toaster />
    </div>
  );
}

export default App;