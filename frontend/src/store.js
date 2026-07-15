import { createStore } from 'redux';

const initialState = {
  hcpId: null,
  formState: {
    hcp: null,
    currentInteraction: null,
    complianceFlags: [],
    followUps: [],
  },
  chatHistory: [],
  loading: false,
  error: null,
};

function rootReducer(state = initialState, action) {
  switch (action.type) {
    case 'SET_HCP_ID':
      return {
        ...state,
        hcpId: action.payload,
      };

    case 'UPDATE_FORM_STATE':
      return {
        ...state,
        formState: action.payload,
      };

    case 'ADD_CHAT_MESSAGE':
      return {
        ...state,
        chatHistory: [...state.chatHistory, action.payload],
      };

    case 'SET_LOADING':
      return {
        ...state,
        loading: action.payload,
      };

    case 'SET_ERROR':
      return {
        ...state,
        error: action.payload,
      };

    case 'CLEAR_CHAT':
      return {
        ...state,
        chatHistory: [],
        formState: initialState.formState,
      };

    default:
      return state;
  }
}

export const store = createStore(rootReducer);
